from unittest.mock import Mock, call, patch

import pytest
import requests

from src.package_event import RefreshOutcome, refresh_canvas_for_package_event
from src.packages import Package

# Which entry Benchling records for each canvas used in these tests.
CANVAS_ENTRIES = {
    "canvas_123": "etr_123456",
    "cnvs_target": "etr_target",
    "cnvs_1": "etr_1",
    "cnvs_a": "etr_a",
    "cnvs_b": "etr_b",
    "cnvs_new": "etr_new",
    "cnvs_other": "etr_other",
}


def canvas_aware_benchling():
    """Fake Benchling client whose canvas lookup follows ``CANVAS_ENTRIES``."""
    client = Mock()
    client.apps.get_canvas_by_id.side_effect = lambda canvas_id: Mock(resource_id=CANVAS_ENTRIES.get(canvas_id))
    return client


@pytest.fixture
def mock_config():
    config = Mock()
    config.aws_region = "us-west-2"
    config.s3_bucket_name = "test-bucket"
    config.quilt_catalog = "test.quiltdata.com"
    config.quilt_write_role_arn = ""
    return config


def test_refresh_canvas_for_package_event_success(mock_config):
    benchling_client = canvas_aware_benchling()

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        mock_fetcher = Mock()
        mock_fetcher.get_package_top_hash.return_value = "abc123"
        mock_fetcher.get_package_metadata.return_value = {
            "canvas_id": "canvas_123",
            "entry_id": "etr_123456",
        }
        mock_fetcher_class.return_value = mock_fetcher

        mock_manager = Mock()
        mock_manager.update_canvas.return_value = {"success": True, "canvas_id": "canvas_123"}
        mock_canvas_manager.return_value = mock_manager

        result = refresh_canvas_for_package_event(
            "benchling/EXP0001",
            "abc123",
            config=mock_config,
            benchling_factory=lambda: benchling_client,
        )

    assert result.outcome == RefreshOutcome.SUCCESS


def test_refresh_canvas_for_package_event_skips_stale_revision(mock_config):
    with patch("src.package_event.PackageFileFetcher") as mock_fetcher_class:
        mock_fetcher = Mock()
        mock_fetcher.get_package_top_hash.return_value = "newer123"
        mock_fetcher_class.return_value = mock_fetcher

        result = refresh_canvas_for_package_event(
            "benchling/EXP0001",
            "abc123",
            config=mock_config,
            benchling_factory=Mock(),
        )

    assert result.outcome == RefreshOutcome.SKIPPED_STALE


def test_refresh_canvas_for_package_event_skips_missing_canvas_target(mock_config):
    with patch("src.package_event.PackageFileFetcher") as mock_fetcher_class:
        mock_fetcher = Mock()
        mock_fetcher.get_package_metadata.return_value = {"entry_id": "etr_123456"}
        mock_fetcher_class.return_value = mock_fetcher

        result = refresh_canvas_for_package_event(
            "benchling/EXP0001",
            None,
            config=mock_config,
            benchling_factory=Mock(),
        )

    assert result.outcome == RefreshOutcome.SKIPPED_NO_CANVAS


def test_refresh_canvas_for_package_event_classifies_http_5xx_as_transient(mock_config):
    response = Mock(status_code=503)
    error = requests.exceptions.HTTPError("server error", response=response)

    with patch("src.package_event.PackageFileFetcher", side_effect=error):
        result = refresh_canvas_for_package_event(
            "benchling/EXP0001",
            None,
            config=mock_config,
            benchling_factory=Mock(),
        )

    assert result.outcome == RefreshOutcome.TRANSIENT_ERROR
    assert result.error_type == "HTTPError"


def test_refresh_canvas_for_package_event_classifies_http_4xx_as_permanent(mock_config):
    response = Mock(status_code=404)
    error = requests.exceptions.HTTPError("not found", response=response)

    with patch("src.package_event.PackageFileFetcher", side_effect=error):
        result = refresh_canvas_for_package_event(
            "benchling/EXP0001",
            None,
            config=mock_config,
            benchling_factory=Mock(),
        )

    assert result.outcome == RefreshOutcome.PERMANENT_ERROR
    assert result.error_type == "HTTPError"


def test_refresh_canvas_for_package_event_classifies_unexpected_error_as_transient(mock_config):
    with patch("src.package_event.PackageFileFetcher", side_effect=RuntimeError("boom")):
        result = refresh_canvas_for_package_event(
            "benchling/EXP0001",
            None,
            config=mock_config,
            benchling_factory=Mock(),
        )

    assert result.outcome == RefreshOutcome.TRANSIENT_ERROR
    assert result.error_type == "RuntimeError"


def test_related_revision_resolves_nested_link_target_by_display_id(mock_config):
    """A nested related package refreshes the actual indexed entry package Canvas."""
    mock_config.quilt_database = "athena-db"
    mock_config.package_key = "experiment_id"
    benchling_client = canvas_aware_benchling()

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.PackageQuery") as mock_query_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        fetcher = Mock()
        fetcher.get_package_top_hash.return_value = "abc123"
        fetcher.get_package_metadata.return_value = {}
        fetcher.get_package_user_metadata.return_value = {"experiment_id": "EXP1"}
        mock_fetcher_class.return_value = fetcher

        entry_package = Package(
            "test.quiltdata.com",
            "test-bucket",
            "ale/EXP1",
            metadata={"entry_id": "etr_target", "canvas_id": "cnvs_target", "display_id": "EXP1"},
        )
        query = Mock()
        query.find_unique_packages.return_value = {"packages": [entry_package]}
        mock_query_class.return_value = query

        manager = Mock()
        manager.update_canvas.return_value = {"success": True, "canvas_id": "cnvs_target"}
        mock_canvas_manager.return_value = manager

        result = refresh_canvas_for_package_event(
            "ale/raw/data1",
            "abc123",
            config=mock_config,
            benchling_factory=lambda: benchling_client,
        )

    assert result.outcome == RefreshOutcome.SUCCESS
    query.find_unique_packages.assert_called_once_with(key="display_id", value="EXP1")
    payload = mock_canvas_manager.call_args.args[2]
    assert payload.entry_id == "etr_target"
    assert payload.canvas_id == "cnvs_target"
    manager.update_canvas.assert_called_once()


def test_bucketless_related_revision_searches_globally_and_reads_target_bucket(mock_config):
    mock_config.s3_bucket_name = ""
    mock_config.quilt_database = "athena-db"
    mock_config.package_key = "experiment_id"

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.PackageQuery") as mock_query_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        source_fetcher = Mock()
        source_fetcher.get_package_top_hash.return_value = "abc123"
        source_fetcher.get_package_metadata.return_value = {}
        source_fetcher.get_package_user_metadata.return_value = {"experiment_id": "EXP1"}
        target_fetcher = Mock()
        target_fetcher.get_package_metadata.return_value = {
            "entry_id": "etr_target",
            "canvas_id": "cnvs_target",
        }
        mock_fetcher_class.side_effect = [source_fetcher, target_fetcher]

        entry_package = Package("test.quiltdata.com", "bucket-b", "ale/EXP1", metadata={})
        query = Mock()
        query.find_unique_packages.return_value = {"packages": [entry_package]}
        mock_query_class.return_value = query

        manager = Mock()
        manager.update_canvas.return_value = {"success": True, "canvas_id": "cnvs_target"}
        mock_canvas_manager.return_value = manager

        result = refresh_canvas_for_package_event(
            "ale/raw/data1",
            "abc123",
            config=mock_config,
            benchling_factory=canvas_aware_benchling,
            bucket="bucket-a",
        )

    assert result.outcome == RefreshOutcome.SUCCESS
    assert mock_query_class.call_args.kwargs["bucket"] == ""
    assert mock_fetcher_class.call_args_list[0].kwargs["bucket"] == "bucket-a"
    assert mock_fetcher_class.call_args_list[1].kwargs["bucket"] == "bucket-b"
    target_fetcher.get_package_metadata.assert_called_once_with("ale/EXP1")


def test_bucketless_partial_target_lookup_still_refreshes_found_canvas(mock_config):
    mock_config.s3_bucket_name = ""
    mock_config.quilt_database = "athena-db"
    mock_config.package_key = "experiment_id"

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.PackageQuery") as mock_query_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        source_fetcher = Mock()
        source_fetcher.get_package_top_hash.return_value = "abc123"
        source_fetcher.get_package_metadata.return_value = {}
        source_fetcher.get_package_user_metadata.return_value = {"experiment_id": "EXP1"}
        mock_fetcher_class.return_value = source_fetcher

        found = Package(
            "test.quiltdata.com",
            "bucket-a",
            "ale/EXP1",
            metadata={"entry_id": "etr_1", "canvas_id": "cnvs_1"},
        )
        query = Mock()
        query.find_unique_packages.return_value = {
            "packages": [found],
            "results": {"errors": {"bucket-b": "Access denied"}},
        }
        mock_query_class.return_value = query

        manager = Mock()
        manager.update_canvas.return_value = {"success": True, "canvas_id": "cnvs_1"}
        mock_canvas_manager.return_value = manager

        result = refresh_canvas_for_package_event(
            "ale/raw/data1",
            "abc123",
            config=mock_config,
            benchling_factory=canvas_aware_benchling,
            bucket="bucket-a",
        )

    assert result.outcome == RefreshOutcome.SUCCESS
    manager.update_canvas.assert_called_once()


def test_link_to_entry_without_package_is_skipped_not_retried(mock_config):
    mock_config.quilt_database = "athena-db"
    mock_config.package_key = "experiment_id"

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.PackageQuery") as mock_query_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        source_fetcher = Mock()
        source_fetcher.get_package_top_hash.return_value = "abc123"
        source_fetcher.get_package_metadata.return_value = {}
        source_fetcher.get_package_user_metadata.return_value = {"experiment_id": "EXP1"}
        mock_fetcher_class.return_value = source_fetcher

        query = Mock()
        query.find_unique_packages.return_value = {
            "packages": [],
            "results": {"errors": {}},
        }
        mock_query_class.return_value = query

        result = refresh_canvas_for_package_event(
            "ale/raw/data1",
            "abc123",
            config=mock_config,
            benchling_factory=canvas_aware_benchling,
        )

    assert result.outcome == RefreshOutcome.SKIPPED_NO_CANVAS
    mock_canvas_manager.assert_not_called()


def test_unreadable_match_does_not_hide_a_readable_one(mock_config):
    mock_config.s3_bucket_name = ""
    mock_config.quilt_database = "athena-db"
    mock_config.package_key = "experiment_id"

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.PackageQuery") as mock_query_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        source_fetcher = Mock()
        source_fetcher.get_package_top_hash.return_value = "abc123"
        source_fetcher.get_package_metadata.return_value = {}
        source_fetcher.get_package_user_metadata.return_value = {"experiment_id": "EXP1"}
        denied_fetcher = Mock()
        denied_fetcher.get_package_metadata.side_effect = RuntimeError("Access denied")
        readable_fetcher = Mock()
        readable_fetcher.get_package_metadata.return_value = {"entry_id": "etr_1", "canvas_id": "cnvs_1"}
        mock_fetcher_class.side_effect = [source_fetcher, denied_fetcher, readable_fetcher]

        query = Mock()
        query.find_unique_packages.return_value = {
            "packages": [
                Package("test.quiltdata.com", "denied-bucket", "ale/EXP1"),
                Package("test.quiltdata.com", "readable-bucket", "ale/EXP1"),
            ],
            "results": {"errors": {}},
        }
        mock_query_class.return_value = query

        manager = Mock()
        manager.update_canvas.return_value = {"success": True}
        mock_canvas_manager.return_value = manager

        result = refresh_canvas_for_package_event(
            "ale/raw/data1",
            "abc123",
            config=mock_config,
            benchling_factory=canvas_aware_benchling,
            bucket="source-bucket",
        )

    assert result.outcome == RefreshOutcome.SUCCESS
    manager.update_canvas.assert_called_once()


def test_failed_linked_canvas_refresh_does_not_fail_the_event(mock_config):
    mock_config.quilt_database = "athena-db"
    mock_config.package_key = "experiment_id"

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.PackageQuery") as mock_query_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        source_fetcher = Mock()
        source_fetcher.get_package_top_hash.return_value = "abc123"
        source_fetcher.get_package_metadata.return_value = {}
        source_fetcher.get_package_user_metadata.return_value = {"eln_entry": ["GONE", "LIVE"]}
        mock_fetcher_class.return_value = source_fetcher

        query = Mock()
        query.find_unique_packages.side_effect = [
            {
                "packages": [
                    Package(
                        "test.quiltdata.com",
                        "test-bucket",
                        "ale/GONE",
                        metadata={"entry_id": "etr_a", "canvas_id": "cnvs_a"},
                    )
                ],
                "results": {"errors": {}},
            },
            {
                "packages": [
                    Package(
                        "test.quiltdata.com",
                        "test-bucket",
                        "ale/LIVE",
                        metadata={"entry_id": "etr_b", "canvas_id": "cnvs_b"},
                    )
                ],
                "results": {"errors": {}},
            },
        ]
        mock_query_class.return_value = query

        manager = Mock()
        manager.update_canvas.side_effect = [RuntimeError("canvas archived"), {"success": True}]
        mock_canvas_manager.return_value = manager

        result = refresh_canvas_for_package_event(
            "ale/raw/data1",
            "abc123",
            config=mock_config,
            benchling_factory=canvas_aware_benchling,
        )

    assert result.outcome == RefreshOutcome.SUCCESS
    assert manager.update_canvas.call_count == 2


def test_failed_old_link_lookup_does_not_block_resolvable_new_canvas(mock_config):
    mock_config.quilt_database = "athena-db"
    mock_config.package_key = "experiment_id"

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.PackageQuery") as mock_query_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        source_fetcher = Mock()
        source_fetcher.get_package_top_hash.return_value = "abc123"
        source_fetcher.get_package_metadata.return_value = {}
        source_fetcher.get_package_user_metadata.return_value = {
            "experiment_id": "OLD",
            "eln_entry": ["NEW"],
        }
        mock_fetcher_class.return_value = source_fetcher

        target_package = Package(
            "test.quiltdata.com",
            "test-bucket",
            "ale/NEW",
            metadata={"entry_id": "etr_new", "canvas_id": "cnvs_new"},
        )
        query = Mock()
        query.find_unique_packages.side_effect = [
            RuntimeError("Athena throttled"),
            {"packages": [target_package], "results": {"errors": {}}},
        ]
        mock_query_class.return_value = query

        manager = Mock()
        manager.update_canvas.return_value = {"success": True, "canvas_id": "cnvs_new"}
        mock_canvas_manager.return_value = manager

        result = refresh_canvas_for_package_event(
            "ale/raw/data1",
            "abc123",
            config=mock_config,
            benchling_factory=canvas_aware_benchling,
        )

    assert result.outcome == RefreshOutcome.SUCCESS
    assert query.find_unique_packages.call_args_list == [
        call(key="display_id", value="OLD"),
        call(key="display_id", value="NEW"),
    ]
    manager.update_canvas.assert_called_once()


def test_direct_redraw_skipped_when_canvas_belongs_to_another_entry(mock_config):
    benchling_client = canvas_aware_benchling()

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        mock_fetcher = Mock()
        mock_fetcher.get_package_top_hash.return_value = "abc123"
        mock_fetcher.get_package_metadata.return_value = {"canvas_id": "cnvs_other", "entry_id": "etr_123456"}
        mock_fetcher_class.return_value = mock_fetcher

        result = refresh_canvas_for_package_event(
            "benchling/EXP0001",
            "abc123",
            config=mock_config,
            benchling_factory=lambda: benchling_client,
        )

    assert result.outcome == RefreshOutcome.SKIPPED_CANVAS_MISMATCH
    benchling_client.apps.get_canvas_by_id.assert_called_once_with("cnvs_other")
    mock_canvas_manager.return_value.update_canvas.assert_not_called()


def _benchling_error(status_code):
    from benchling_sdk.errors import BenchlingError

    return BenchlingError(status_code, {}, None, None, None)


def _refresh_direct(mock_config, benchling_client):
    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        mock_fetcher = Mock()
        mock_fetcher.get_package_top_hash.return_value = "abc123"
        mock_fetcher.get_package_metadata.return_value = {"canvas_id": "canvas_123", "entry_id": "etr_123456"}
        mock_fetcher_class.return_value = mock_fetcher

        result = refresh_canvas_for_package_event(
            "benchling/EXP0001",
            "abc123",
            config=mock_config,
            benchling_factory=lambda: benchling_client,
        )
    return result, mock_canvas_manager


@pytest.mark.parametrize(
    "failure",
    [
        Exception("Benchling unavailable"),
        requests.exceptions.ConnectionError("connection reset"),
        requests.exceptions.Timeout("timed out"),
        "429",
        "503",
    ],
)
def test_direct_redraw_retried_when_canvas_lookup_fails_transiently(mock_config, failure):
    """A lookup that couldn't be answered is retried, never taken as a confirmed mismatch."""
    benchling_client = Mock()
    side_effect = _benchling_error(int(failure)) if isinstance(failure, str) else failure
    benchling_client.apps.get_canvas_by_id.side_effect = side_effect

    result, mock_canvas_manager = _refresh_direct(mock_config, benchling_client)

    assert result.outcome == RefreshOutcome.TRANSIENT_ERROR
    assert result.error_type == "CanvasLookupFailed"
    mock_canvas_manager.return_value.update_canvas.assert_not_called()


@pytest.mark.parametrize("status_code", [404, 403])
def test_direct_redraw_skipped_when_benchling_has_no_such_canvas_for_us(mock_config, status_code):
    """A definitive answer (not found, or not ours to read) is a mismatch: skip, don't retry."""
    benchling_client = Mock()
    benchling_client.apps.get_canvas_by_id.side_effect = _benchling_error(status_code)

    result, mock_canvas_manager = _refresh_direct(mock_config, benchling_client)

    assert result.outcome == RefreshOutcome.SKIPPED_CANVAS_MISMATCH
    mock_canvas_manager.return_value.update_canvas.assert_not_called()


def test_direct_redraw_skipped_when_canvas_has_no_entry(mock_config):
    benchling_client = Mock()
    benchling_client.apps.get_canvas_by_id.return_value = Mock(resource_id=None)

    result, mock_canvas_manager = _refresh_direct(mock_config, benchling_client)

    assert result.outcome == RefreshOutcome.SKIPPED_CANVAS_MISMATCH
    mock_canvas_manager.return_value.update_canvas.assert_not_called()


def test_linked_redraw_skipped_when_its_canvas_lookup_fails(mock_config):
    """Linked canvases are best effort: a failed lookup skips that redraw and the event still succeeds."""
    mock_config.quilt_database = "athena-db"
    mock_config.package_key = "experiment_id"
    benchling_client = Mock()
    benchling_client.apps.get_canvas_by_id.side_effect = _benchling_error(503)

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.PackageQuery") as mock_query_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        fetcher = Mock()
        fetcher.get_package_top_hash.return_value = "abc123"
        fetcher.get_package_metadata.return_value = {}
        fetcher.get_package_user_metadata.return_value = {"experiment_id": "EXP1"}
        mock_fetcher_class.return_value = fetcher

        entry_package = Package(
            "test.quiltdata.com",
            "test-bucket",
            "ale/EXP1",
            metadata={"entry_id": "etr_target", "canvas_id": "cnvs_target", "display_id": "EXP1"},
        )
        query = Mock()
        query.find_unique_packages.return_value = {"packages": [entry_package]}
        mock_query_class.return_value = query

        result = refresh_canvas_for_package_event(
            "ale/raw/data1",
            "abc123",
            config=mock_config,
            benchling_factory=lambda: benchling_client,
        )

    assert result.outcome == RefreshOutcome.SUCCESS
    benchling_client.apps.get_canvas_by_id.assert_called_once_with("cnvs_target")
    mock_canvas_manager.return_value.update_canvas.assert_not_called()


def test_linked_redraw_skipped_when_canvas_belongs_to_another_entry(mock_config):
    """A linked entry's metadata naming another entry's canvas does not redraw it."""
    mock_config.quilt_database = "athena-db"
    mock_config.package_key = "experiment_id"

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.PackageQuery") as mock_query_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        fetcher = Mock()
        fetcher.get_package_top_hash.return_value = "abc123"
        fetcher.get_package_metadata.return_value = {}
        fetcher.get_package_user_metadata.return_value = {"experiment_id": "EXP1"}
        mock_fetcher_class.return_value = fetcher

        entry_package = Package(
            "test.quiltdata.com",
            "test-bucket",
            "ale/EXP1",
            metadata={"entry_id": "etr_target", "canvas_id": "cnvs_other", "display_id": "EXP1"},
        )
        query = Mock()
        query.find_unique_packages.return_value = {"packages": [entry_package]}
        mock_query_class.return_value = query

        result = refresh_canvas_for_package_event(
            "ale/raw/data1",
            "abc123",
            config=mock_config,
            benchling_factory=canvas_aware_benchling,
        )

    assert result.outcome == RefreshOutcome.SUCCESS
    mock_canvas_manager.return_value.update_canvas.assert_not_called()


def test_a_push_redraws_the_entry_named_under_the_key_in_any_case(mock_config):
    """Keys compare lowercased, as the searches compare them."""
    mock_config.quilt_database = "athena-db"
    mock_config.package_key = "experiment_id"
    benchling_client = canvas_aware_benchling()

    with (
        patch("src.package_event.PackageFileFetcher") as mock_fetcher_class,
        patch("src.package_event.PackageQuery") as mock_query_class,
        patch("src.package_event.CanvasManager") as mock_canvas_manager,
    ):
        fetcher = Mock()
        fetcher.get_package_top_hash.return_value = "abc123"
        fetcher.get_package_metadata.return_value = {}
        fetcher.get_package_user_metadata.return_value = {"Experiment_ID": "EXP1", "ELN_Entry": ["EXP2"]}
        mock_fetcher_class.return_value = fetcher

        query = Mock()
        query.find_unique_packages.return_value = {"packages": []}
        mock_query_class.return_value = query
        mock_canvas_manager.return_value = Mock()

        refresh_canvas_for_package_event(
            "ale/raw/data1",
            "abc123",
            config=mock_config,
            benchling_factory=lambda: benchling_client,
        )

    assert query.find_unique_packages.call_args_list == [
        call(key="display_id", value="EXP1"),
        call(key="display_id", value="EXP2"),
    ]
