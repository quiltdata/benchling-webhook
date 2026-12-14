"""Tests for package_query module."""

import json
from unittest.mock import Mock, call, patch

import pytest

from src.package_query import ELN_ENTRY_KEY, PackageQuery
from src.packages import Package


class TestPackageQueryImports:
    """Tests to ensure all imports work correctly."""

    def test_module_imports(self):
        """Test that the module can be imported without errors."""
        # This test will fail if there are import errors at module load time
        from src import package_query

        assert hasattr(package_query, "PackageQuery")

    def test_package_class_available(self):
        """Test that Package class is available for use."""
        from src.packages import Package

        # Verify Package is imported and available
        assert Package is not None


class TestPackageQuery:
    """Tests for PackageQuery class."""

    @patch("src.package_query.RoleManager")
    def test_init(self, mock_role_manager_class):
        """Test PackageQuery initialization."""
        # Mock AWS clients
        mock_athena = Mock()

        # Mock RoleManager to return a session that creates the mock Athena client
        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.return_value = mock_athena
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="test-bucket",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
        )

        assert query.bucket == "test-bucket"
        assert query.catalog_url == "catalog.example.com"
        assert query.database == "test_db"
        assert query.region == "us-west-2"

    @patch("src.package_query.RoleManager")
    @patch("src.package_query.os.getenv")
    def test_init_without_database_raises(self, mock_getenv, mock_role_manager_class):
        """Test that initialization without database raises ValueError."""
        # Mock os.getenv to return None for QUILT_DATABASE
        mock_getenv.side_effect = lambda key, default=None: (
            default if key == "QUILT_DATABASE" else ("us-east-1" if key == "AWS_REGION" else None)
        )

        with pytest.raises(ValueError, match="database parameter or QUILT_DATABASE"):
            PackageQuery(
                bucket="test-bucket",
                catalog_url="catalog.example.com",
            )

    @patch("src.package_query.RoleManager")
    def test_find_unique_packages_returns_package_instances(self, mock_role_manager_class):
        """Test that find_unique_packages returns Package instances."""
        # Mock AWS clients
        mock_athena = Mock()

        # Mock query execution
        mock_athena.start_query_execution.return_value = {"QueryExecutionId": "test-query-id"}
        mock_athena.get_query_execution.return_value = {"QueryExecution": {"Status": {"State": "SUCCEEDED"}}}
        mock_athena.get_query_results.return_value = {
            "ResultSet": {
                "Rows": [
                    # Header row
                    {
                        "Data": [
                            {"VarCharValue": "pkg_name"},
                            {"VarCharValue": "timestamp"},
                            {"VarCharValue": "message"},
                            {"VarCharValue": "user_meta"},
                        ]
                    },
                    # Data row
                    {
                        "Data": [
                            {"VarCharValue": "benchling/etr_123"},
                            {"VarCharValue": "latest"},
                            {"VarCharValue": "Test package"},
                            {"VarCharValue": '{"entry_id": "etr_123"}'},
                        ]
                    },
                ]
            }
        }

        # Mock RoleManager to return a session that creates the mock Athena client
        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.return_value = mock_athena
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="test-bucket",
            catalog_url="catalog.example.com",
            database="test_db",
        )

        result = query.find_unique_packages("entry_id", "etr_123")

        # Verify result structure
        assert "packages" in result
        assert "results" in result
        assert isinstance(result["packages"], list)
        assert len(result["packages"]) == 1

        # Verify Package instance
        package = result["packages"][0]
        assert package.package_name == "benchling/etr_123"
        assert package.bucket == "test-bucket"
        assert package.catalog_base_url == "catalog.example.com"

    @patch("src.package_query.RoleManager")
    def test_find_unique_packages_bucketless_searches_all_package_views(self, mock_role_manager_class):
        """Bucketless PackageQuery searches every discovered package view."""
        mock_athena = Mock()

        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.return_value = mock_athena
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(bucket="", catalog_url="catalog.example.com", database="test_db")
        query._list_package_view_buckets = Mock(return_value=["bucket-a", "bucket-b"])
        query._find_unique_packages_in_bucket = Mock(
            side_effect=lambda bucket, _key, _value, _timeout=30, array_key=None, pinned=False: {
                "packages": [Package("catalog.example.com", bucket, f"benchling/pkg-{bucket[-1]}")],
                "results": {
                    "rows": [{"pkg_name": f"benchling/pkg-{bucket[-1]}"}],
                    "package_info": {
                        f"benchling/pkg-{bucket[-1]}": {
                            "bucket": bucket,
                            "versions": [],
                            "metadata": {"experiment_id": "EXP-1"},
                            "timestamp": "latest",
                            "message": bucket[-1].upper(),
                        }
                    },
                },
            }
        )

        result = query.find_unique_packages("experiment_id", "EXP-1")

        assert [(pkg.bucket, pkg.package_name) for pkg in result["packages"]] == [
            ("bucket-a", "benchling/pkg-a"),
            ("bucket-b", "benchling/pkg-b"),
        ]
        query._list_package_view_buckets.assert_called_once()
        assert query._find_unique_packages_in_bucket.call_count == 2

    @patch("src.package_query.RoleManager")
    def test_find_unique_packages_bucketless_continues_after_bucket_error(self, mock_role_manager_class):
        """Bucketless PackageQuery returns accessible matches even when some bucket views fail."""
        mock_athena = Mock()
        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.return_value = mock_athena
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(bucket="", catalog_url="catalog.example.com", database="test_db")
        query._list_package_view_buckets = Mock(return_value=["bucket-a", "bucket-b"])

        def search_bucket(bucket, _key, _value, _timeout=30, array_key=None, pinned=False):
            if bucket == "bucket-a":
                raise RuntimeError("Access denied")
            return {
                "packages": [Package("catalog.example.com", "bucket-b", "benchling/pkg-b")],
                "results": {
                    "rows": [{"pkg_name": "benchling/pkg-b"}],
                    "package_info": {
                        "benchling/pkg-b": {
                            "bucket": "bucket-b",
                            "versions": [],
                            "metadata": {"experiment_id": "EXP-1"},
                            "timestamp": "latest",
                            "message": "B",
                        }
                    },
                },
            }

        query._find_unique_packages_in_bucket = Mock(side_effect=search_bucket)

        result = query.find_unique_packages("experiment_id", "EXP-1")

        assert [(pkg.bucket, pkg.package_name) for pkg in result["packages"]] == [("bucket-b", "benchling/pkg-b")]
        assert result["results"]["errors"] == {"bucket-a": "Access denied"}


class TestPackageQueryIceberg:
    """Tests for Iceberg-backed bucketless search path."""

    @patch("src.package_query.RoleManager")
    def test_iceberg_query_taken_when_configured(self, mock_role_manager_class):
        """Bucketless + iceberg_database uses Iceberg path, not fanout."""
        mock_athena = Mock()
        mock_glue = Mock()

        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.side_effect = lambda service, **kw: {
            "athena": mock_athena,
            "glue": mock_glue,
        }[service]
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
            iceberg_database="iceberg_db",
        )

        # Mock the Iceberg methods so we don't need real Glue data
        query._list_iceberg_manifest_buckets = Mock(return_value=["bucket-a", "bucket-b"])
        query._execute_query = Mock(
            return_value=[
                {
                    "pkg_name": "benchling/pkg-a",
                    "timestamp": "latest",
                    "message": "A",
                    "user_meta": '{"experiment_id": "EXP-1"}',
                    "_src_bucket": "bucket-a",
                },
                {
                    "pkg_name": "benchling/pkg-b",
                    "timestamp": "latest",
                    "message": "B",
                    "user_meta": '{"experiment_id": "EXP-1"}',
                    "_src_bucket": "bucket-b",
                },
            ]
        )

        result = query.find_unique_packages("experiment_id", "EXP-1")

        assert [(pkg.bucket, pkg.package_name) for pkg in result["packages"]] == [
            ("bucket-a", "benchling/pkg-a"),
            ("bucket-b", "benchling/pkg-b"),
        ]
        query._list_iceberg_manifest_buckets.assert_called_once()
        assert query._execute_query.call_count == 1  # single query, not fanout

    @patch("src.package_query.RoleManager")
    def test_iceberg_skipped_when_not_configured(self, mock_role_manager_class):
        """Bucketless without iceberg_database falls back to fanout."""
        mock_athena = Mock()

        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.return_value = mock_athena
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
        )
        # Should use fanout path
        query._list_package_view_buckets = Mock(return_value=[])
        query._find_unique_packages_in_bucket = Mock(return_value={"packages": [], "results": {}})

        result = query.find_unique_packages("experiment_id", "EXP-1")

        query._list_package_view_buckets.assert_called_once()
        assert query._find_unique_packages_in_bucket.call_count == 0  # no buckets to search
        assert result["packages"] == []

    @patch("src.package_query.RoleManager")
    def test_single_bucket_taken_when_bucket_set(self, mock_role_manager_class):
        """When bucket is set, single-bucket path is used even with iceberg_database."""
        mock_athena = Mock()

        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.return_value = mock_athena
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="my-bucket",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
            iceberg_database="iceberg_db",
        )
        query._find_unique_packages_in_bucket = Mock(
            return_value={
                "packages": [Package("catalog.example.com", "my-bucket", "benchling/pkg")],
                "results": {},
            }
        )

        result = query.find_unique_packages("experiment_id", "EXP-1")

        query._find_unique_packages_in_bucket.assert_called_once_with(
            "my-bucket", "experiment_id", "EXP-1", array_key=None, pinned=False
        )
        assert len(result["packages"]) == 1

    @patch("src.package_query.RoleManager")
    def test_iceberg_empty_when_no_tables_found(self, mock_role_manager_class):
        """Iceberg path returns empty when no manifest tables exist."""
        mock_athena = Mock()
        mock_glue = Mock()

        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.side_effect = lambda service, **kw: {
            "athena": mock_athena,
            "glue": mock_glue,
        }[service]
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
            iceberg_database="iceberg_db",
        )

        # Mock Glue to return no matching tables
        mock_glue.get_tables.return_value = {
            "TableList": [
                {"Name": "bucket_a_some_other_table"},
                {"Name": "bucket_a_package_revision"},
            ]
        }

        result = query.find_unique_packages("experiment_id", "EXP-1")

        assert result["packages"] == []
        assert not result["results"]["errors"]

    @patch("src.package_query.RoleManager")
    def test_iceberg_build_union_query(self, mock_role_manager_class):
        """Iceberg UNION ALL query has correct structure."""
        mock_athena = Mock()
        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.return_value = mock_athena
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
            iceberg_database="iceberg_db",
        )

        sql = query._build_iceberg_union_query(
            ["bucket-a", "bucket-b"],
            "experiment_id",
            "EXP-1",
        )

        # Should reference Iceberg database
        assert '"iceberg_db".' in sql
        # Should have UNION ALL
        assert "UNION ALL" in sql
        # Should reference both buckets
        assert "bucket-a" in sql
        assert "bucket-b" in sql
        # metadata is already a JSON document string; project it raw. Wrapping
        # it in json_format(CAST(... AS JSON)) double-encodes, because Trino's
        # VARCHAR→JSON cast wraps the string instead of parsing it (#399).
        assert "m.metadata AS user_meta" in sql
        assert "json_format" not in sql
        # metadata is a JSON string (from user_meta), not a native STRUCT, so
        # it must be filtered via json_extract_scalar to avoid TYPE_MISMATCH.
        assert "json_extract_scalar(m.metadata, '$.experiment_id')" in sql
        assert "m.metadata.experiment_id" not in sql
        # Should have _src_bucket alias
        assert "_src_bucket" in sql
        # Should filter on 'latest' tag
        assert "tag_name = 'latest'" in sql
        # Should constrain the selected revision to the latest tag top_hash
        assert "r.top_hash = t.top_hash" in sql
        # Should join package_revision + package_manifest + package_tag
        assert "package_revision" in sql
        assert "package_manifest" in sql
        assert "package_tag" in sql

    @patch("src.package_query.RoleManager")
    def test_iceberg_rejects_unsafe_metadata_key(self, mock_role_manager_class):
        """Metadata keys used as SQL identifiers must be validated."""
        mock_athena = Mock()
        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.return_value = mock_athena
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
            iceberg_database="iceberg_db",
        )

        with pytest.raises(RuntimeError, match="Invalid metadata key"):
            query.find_unique_packages("experiment-id", "EXP-1")

    @patch("src.package_query.RoleManager")
    def test_iceberg_non_object_metadata_keeps_package_match(self, mock_role_manager_class):
        """Athena STRUCT serialization problems should not hide package matches."""
        mock_athena = Mock()
        mock_glue = Mock()

        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.side_effect = lambda service, **kw: {
            "athena": mock_athena,
            "glue": mock_glue,
        }[service]
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
            iceberg_database="iceberg_db",
        )

        query._list_iceberg_manifest_buckets = Mock(return_value=["bucket-a"])
        query._execute_query = Mock(
            return_value=[
                {
                    "pkg_name": "benchling/pkg-a",
                    "timestamp": "latest",
                    "message": "A",
                    "user_meta": '["EXP-1"]',
                    "_src_bucket": "bucket-a",
                }
            ]
        )

        result = query.find_unique_packages("experiment_id", "EXP-1")

        assert [(pkg.bucket, pkg.package_name) for pkg in result["packages"]] == [
            ("bucket-a", "benchling/pkg-a"),
        ]
        assert result["results"]["package_info"]["bucket-a/benchling/pkg-a"]["metadata"] == {
            "experiment_id": "EXP-1",
        }

    @patch("src.package_query.RoleManager")
    def test_iceberg_double_encoded_metadata_parses(self, mock_role_manager_class):
        """Double-encoded user_meta (a JSON string wrapping the document, as
        produced by Trino's VARCHAR→JSON cast, #399) must round-trip to the
        full metadata dict, not the {key: value} fallback."""
        mock_athena = Mock()
        mock_glue = Mock()

        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.side_effect = lambda service, **kw: {
            "athena": mock_athena,
            "glue": mock_glue,
        }[service]
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
            iceberg_database="iceberg_db",
        )

        metadata = {"experiment_id": "EXP-1", "entry_id": "etr_123", "canvas_id": "cnvs_abc"}
        query._list_iceberg_manifest_buckets = Mock(return_value=["bucket-a"])
        query._execute_query = Mock(
            return_value=[
                {
                    "pkg_name": "benchling/pkg-a",
                    "timestamp": "latest",
                    "message": "A",
                    "user_meta": json.dumps(json.dumps(metadata)),
                    "_src_bucket": "bucket-a",
                }
            ]
        )

        result = query.find_unique_packages("experiment_id", "EXP-1")

        assert result["results"]["package_info"]["bucket-a/benchling/pkg-a"]["metadata"] == metadata

    @patch("src.package_query.RoleManager")
    def test_iceberg_glue_access_denied_reports_glue_database(self, mock_role_manager_class):
        """Glue table-list permission failures should not be reported as Athena DB failures."""
        mock_athena = Mock()

        class FakeGlueAccessDenied(Exception):
            operation_name = "GetTables"
            response = {"Error": {"Code": "AccessDeniedException"}}

            def __str__(self):
                return "AccessDeniedException: not authorized"

        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.return_value = mock_athena
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
            iceberg_database="iceberg_db",
        )
        query._list_iceberg_manifest_buckets = Mock(side_effect=FakeGlueAccessDenied())

        with pytest.raises(RuntimeError, match="AWS Glue access denied"):
            query.find_unique_packages("experiment_id", "EXP-1")

    @patch("src.package_query.RoleManager")
    def test_iceberg_with_multiple_matches_per_bucket(self, mock_role_manager_class):
        """Iceberg path handles multiple packages from same bucket."""
        mock_athena = Mock()
        mock_glue = Mock()

        mock_role_manager = Mock()
        mock_session = Mock()
        mock_session.client.side_effect = lambda service, **kw: {
            "athena": mock_athena,
            "glue": mock_glue,
        }[service]
        mock_role_manager._get_or_create_session.return_value = (mock_session, None)
        mock_role_manager.role_arn = None
        mock_role_manager._session = None
        mock_role_manager._expires_at = None
        mock_role_manager_class.return_value = mock_role_manager

        query = PackageQuery(
            bucket="",
            catalog_url="catalog.example.com",
            database="test_db",
            region="us-west-2",
            iceberg_database="iceberg_db",
        )

        mock_glue.get_tables.return_value = {
            "TableList": [
                {"Name": "bucket_a_package_manifest"},
            ]
        }

        query._execute_query = Mock(
            return_value=[
                {
                    "pkg_name": "benchling/pkg-1",
                    "timestamp": "latest",
                    "message": "v1",
                    "user_meta": '{"experiment_id": "EXP-1"}',
                    "_src_bucket": "bucket-a",
                },
                {
                    "pkg_name": "benchling/pkg-2",
                    "timestamp": "latest",
                    "message": "v2",
                    "user_meta": '{"experiment_id": "EXP-1"}',
                    "_src_bucket": "bucket-a",
                },
            ]
        )

        result = query.find_unique_packages("experiment_id", "EXP-1")

        assert len(result["packages"]) == 2
        assert [(p.bucket, p.package_name) for p in result["packages"]] == [
            ("bucket-a", "benchling/pkg-1"),
            ("bucket-a", "benchling/pkg-2"),
        ]


# --- RO-Crate linking by eln_entry (#401) -----------------------------------

# Package metadata as the Quilt RO-Crate profile projects it: every role is a list.
CRATE_META = {
    "package_name": "lab/crate",
    "creator": ["Jane Doe"],
    "producer": ["Assay Development", "Laboratory Operations"],
    "instrument": ["Plate Reader 1"],
    "instrument_id": ["INST-000456"],
    "eln_entry": ["EXP-1"],
}
# A package tagged by hand in the catalog with the scalar pkg_key.
TAGGED_META = {"experiment_id": "EXP-1"}
# A crate package that was also tagged by hand: matches both ways.
BOTH_META = {"experiment_id": "EXP-1", "eln_entry": ["EXP-1"]}
# eln_entry typed by hand in the catalog's metadata editor: a string, not a list.
HAND_TYPED_META = {"eln_entry": "EXP-1"}


def _make_query(mock_role_manager_class, *, bucket, iceberg_database=None, athena=None):
    """Build a PackageQuery whose AWS clients are mocks."""
    clients = {"athena": athena or Mock(), "glue": Mock()}
    mock_session = Mock()
    mock_session.client.side_effect = lambda service, **kw: clients[service]
    mock_role_manager = Mock()
    mock_role_manager._get_or_create_session.return_value = (mock_session, None)
    mock_role_manager.role_arn = None
    mock_role_manager._session = None
    mock_role_manager._expires_at = None
    mock_role_manager_class.return_value = mock_role_manager
    return PackageQuery(
        bucket=bucket,
        catalog_url="catalog.example.com",
        database="test_db",
        region="us-west-2",
        iceberg_database=iceberg_database,
    )


def _row(pkg_name, metadata, bucket=None):
    row = {"pkg_name": pkg_name, "timestamp": "latest", "message": None, "user_meta": json.dumps(metadata)}
    if bucket:
        row["_src_bucket"] = bucket
    return row


class TestPackageQueryElnEntry:
    """Packages link to an entry through eln_entry: a list from an RO-Crate, or a string typed in the catalog."""

    def test_eln_entry_key_matches_profile(self):
        assert ELN_ENTRY_KEY == "eln_entry"

    @patch("src.package_query.RoleManager")
    def test_predicate_matches_scalar_key_or_array_key(self, mock_role_manager_class):
        query = _make_query(mock_role_manager_class, bucket="lab-bucket")

        predicate = query._metadata_match_predicate("user_meta", "experiment_id", "EXP-1", ELN_ENTRY_KEY)

        assert predicate == (
            "(json_extract_scalar(user_meta, '$.experiment_id') = 'EXP-1'"
            " OR json_array_contains(json_extract(user_meta, '$.eln_entry'), 'EXP-1')"
            " OR json_extract_scalar(user_meta, '$.eln_entry') = 'EXP-1')"
        )

    @patch("src.package_query.RoleManager")
    def test_predicate_without_array_key_is_scalar_only(self, mock_role_manager_class):
        query = _make_query(mock_role_manager_class, bucket="lab-bucket")

        predicate = query._metadata_match_predicate("user_meta", "experiment_id", "EXP-1")

        assert predicate == "(json_extract_scalar(user_meta, '$.experiment_id') = 'EXP-1')"

    @patch("src.package_query.RoleManager")
    def test_predicate_escapes_quotes_in_value(self, mock_role_manager_class):
        query = _make_query(mock_role_manager_class, bucket="lab-bucket")

        predicate = query._metadata_match_predicate("m.metadata", "experiment_id", "O'Brien-1", ELN_ENTRY_KEY)

        assert predicate.count("'O''Brien-1'") == 3
        assert "'O'Brien-1'" not in predicate

    @patch("src.package_query.RoleManager")
    def test_unsafe_array_key_is_rejected_before_any_query(self, mock_role_manager_class):
        """A bad array key must fail the search, not become a per-bucket fanout error."""
        query = _make_query(mock_role_manager_class, bucket="")
        query._list_package_view_buckets = Mock(return_value=["bucket-a"])
        query._execute_query = Mock(return_value=[])

        with pytest.raises(RuntimeError, match="Invalid metadata key"):
            query.find_unique_packages("experiment_id", "EXP-1", array_key="eln_entry') OR (1=1")

        query._list_package_view_buckets.assert_not_called()
        query._execute_query.assert_not_called()

    @patch("src.package_query.RoleManager")
    def test_bucket_query_ands_latest_onto_parenthesized_predicate(self, mock_role_manager_class):
        """Without parentheses, `a OR b AND timestamp = 'latest'` would return old revisions."""
        athena = Mock()
        athena.start_query_execution.return_value = {"QueryExecutionId": "q-1"}
        athena.get_query_execution.return_value = {"QueryExecution": {"Status": {"State": "SUCCEEDED"}}}
        athena.get_query_results.return_value = {"ResultSet": {"Rows": []}}
        query = _make_query(mock_role_manager_class, bucket="lab-bucket", athena=athena)

        query.find_unique_packages("experiment_id", "EXP-1", array_key=ELN_ENTRY_KEY)

        sql = " ".join(athena.start_query_execution.call_args.kwargs["QueryString"].split())
        assert '"test_db"."lab-bucket_packages-view"' in sql
        assert (
            "WHERE (json_extract_scalar(user_meta, '$.experiment_id') = 'EXP-1'"
            " OR json_array_contains(json_extract(user_meta, '$.eln_entry'), 'EXP-1')"
            " OR json_extract_scalar(user_meta, '$.eln_entry') = 'EXP-1')"
            " AND timestamp = 'latest'"
        ) in sql

    @patch("src.package_query.RoleManager")
    def test_bucket_query_ranks_key_matches_first_under_the_limit(self, mock_role_manager_class):
        """Crate matches compete for the LIMIT only after every package linked by the scalar key."""
        query = _make_query(mock_role_manager_class, bucket="lab-bucket")
        query._execute_query = Mock(return_value=[])

        query.find_unique_packages("experiment_id", "EXP-1", array_key=ELN_ENTRY_KEY)

        sql = " ".join(query._execute_query.call_args.args[0].split())
        assert sql.endswith(
            "AND timestamp = 'latest'"
            " ORDER BY CASE WHEN (json_extract_scalar(user_meta, '$.experiment_id') = 'EXP-1') THEN 0 ELSE 1 END,"
            " pkg_name LIMIT 100"
        )

    @patch("src.package_query.RoleManager")
    def test_bucket_query_without_array_key_is_scalar_only(self, mock_role_manager_class):
        """Callers that pass no array key (e.g. scripts/test_query.py) keep the scalar-only lookup."""
        query = _make_query(mock_role_manager_class, bucket="lab-bucket")
        query._execute_query = Mock(return_value=[])

        query.find_unique_packages("experiment_id", "EXP-1")

        sql = " ".join(query._execute_query.call_args.args[0].split())
        assert "WHERE (json_extract_scalar(user_meta, '$.experiment_id') = 'EXP-1') AND timestamp = 'latest'" in sql
        assert sql.endswith("ORDER BY pkg_name LIMIT 100")
        assert "json_array_contains" not in sql
        assert "eln_entry" not in sql

    @patch("src.package_query.RoleManager")
    def test_bucket_lists_crate_tagged_and_both_once(self, mock_role_manager_class):
        query = _make_query(mock_role_manager_class, bucket="lab-bucket")
        query._execute_query = Mock(
            return_value=[
                _row("lab/crate", CRATE_META),
                _row("lab/tagged", TAGGED_META),
                _row("lab/both", BOTH_META),
                _row("lab/hand-typed", HAND_TYPED_META),
            ]
        )

        result = query.find_unique_packages("experiment_id", "EXP-1", array_key=ELN_ENTRY_KEY)

        # One query covers every link style, so a package matching several is one row.
        assert query._execute_query.call_count == 1
        assert [(p.bucket, p.package_name) for p in result["packages"]] == [
            ("lab-bucket", "lab/both"),
            ("lab-bucket", "lab/crate"),
            ("lab-bucket", "lab/hand-typed"),
            ("lab-bucket", "lab/tagged"),
        ]
        metadata = {p.package_name: p.metadata for p in result["packages"]}
        assert metadata == {
            "lab/both": BOTH_META,
            "lab/crate": CRATE_META,
            "lab/hand-typed": HAND_TYPED_META,
            "lab/tagged": TAGGED_META,
        }

    @patch("src.package_query.RoleManager")
    def test_bucketless_fanout_passes_array_key_to_every_bucket(self, mock_role_manager_class):
        query = _make_query(mock_role_manager_class, bucket="")
        query._list_package_view_buckets = Mock(return_value=["bucket-a", "bucket-b"])
        query._find_unique_packages_in_bucket = Mock(
            return_value={"packages": [], "results": {"rows": [], "package_info": {}}}
        )

        query.find_unique_packages("experiment_id", "EXP-1", array_key=ELN_ENTRY_KEY)

        query._find_unique_packages_in_bucket.assert_has_calls(
            [
                call("bucket-a", "experiment_id", "EXP-1", 10, array_key=ELN_ENTRY_KEY, pinned=False),
                call("bucket-b", "experiment_id", "EXP-1", 10, array_key=ELN_ENTRY_KEY, pinned=False),
            ],
            any_order=True,
        )

    @patch("src.package_query.RoleManager")
    def test_iceberg_query_matches_eln_entry_in_every_branch(self, mock_role_manager_class):
        query = _make_query(mock_role_manager_class, bucket="", iceberg_database="iceberg_db")

        sql = query._build_iceberg_union_query(["bucket-a", "bucket-b"], "experiment_id", "EXP-1", ELN_ENTRY_KEY)

        where = (
            "WHERE (json_extract_scalar(m.metadata, '$.experiment_id') = 'EXP-1'"
            " OR json_array_contains(json_extract(m.metadata, '$.eln_entry'), 'EXP-1')"
            " OR json_extract_scalar(m.metadata, '$.eln_entry') = 'EXP-1')"
        )
        assert sql.count(where) == 2
        # The #399 fix still holds: metadata is projected raw.
        assert "m.metadata AS user_meta" in sql

    @patch("src.package_query.RoleManager")
    def test_iceberg_lists_crate_tagged_and_both_once(self, mock_role_manager_class):
        query = _make_query(mock_role_manager_class, bucket="", iceberg_database="iceberg_db")
        query._list_iceberg_manifest_buckets = Mock(return_value=["bucket-a", "bucket-b"])
        query._execute_query = Mock(
            return_value=[
                _row("lab/crate", CRATE_META, "bucket-a"),
                _row("lab/both", BOTH_META, "bucket-b"),
                # Two revisions sharing the latest top_hash join to the tag twice.
                _row("lab/both", BOTH_META, "bucket-b"),
                _row("lab/tagged", TAGGED_META, "bucket-b"),
            ]
        )

        result = query.find_unique_packages("experiment_id", "EXP-1", array_key=ELN_ENTRY_KEY)

        assert query._execute_query.call_count == 1
        sql = query._execute_query.call_args.args[0]
        assert "json_array_contains(json_extract(m.metadata, '$.eln_entry'), 'EXP-1')" in sql
        assert [(p.bucket, p.package_name) for p in result["packages"]] == [
            ("bucket-a", "lab/crate"),
            ("bucket-b", "lab/both"),
            ("bucket-b", "lab/tagged"),
        ]
        assert result["packages"][0].metadata == CRATE_META
        assert result["packages"][2].metadata == TAGGED_META


@pytest.mark.parametrize("bucket,iceberg_database", [("lab-bucket", ""), ("", "iceberg_db")])
@patch("src.package_query.RoleManager")
def test_pinned_search_carries_top_hash(mock_role_manager_class, bucket, iceberg_database):
    """Only a pinned search puts the selected top_hash on each Package."""
    mock_role_manager_class.return_value._get_or_create_session.return_value = (Mock(), None)
    query = PackageQuery(
        bucket=bucket, catalog_url="catalog.example.com", database="test_db", iceberg_database=iceberg_database
    )
    query._list_iceberg_manifest_buckets = Mock(return_value=["lab-bucket"])
    row = {"pkg_name": "lab/data", "user_meta": "{}", "top_hash": "abc123", "_src_bucket": "lab-bucket"}
    query._execute_query = Mock(return_value=[row])

    assert query.find_unique_packages("experiment_id", "EXP-1", pinned=True)["packages"][0].top_hash == "abc123"
    assert "top_hash" in query._execute_query.call_args.args[0].split("FROM")[0]
    assert query.find_unique_packages("experiment_id", "EXP-1")["packages"][0].top_hash is None


class TestRelatedPackageQuery:
    """Newest-first same-prefix discovery stays bounded and reports failures."""

    @staticmethod
    def _query():
        query = object.__new__(PackageQuery)
        query.database = "test_db"
        query.catalog_url = "catalog.example.com"
        query.iceberg_database = ""
        query.stack_database = ""
        query.bucket = ""
        query.logger = Mock()
        return query

    def test_bucket_query_filters_prefix_linkage_and_uses_lookahead_limit(self):
        query = self._query()
        query._execute_query = Mock(
            return_value=[
                {
                    "pkg_name": "ale_team/raw-1",
                    "top_hash": "abc",
                    "message": "instrument output",
                    "user_meta": '{"creator": "A"}',
                    "modified_at": "1793181000",
                }
            ]
        )

        result = query._find_related_packages_in_bucket(
            "lab-bucket",
            "ale_team",
            "ale_team/EXP1",
            "experiment_id",
            "EXP1",
            6,
            ELN_ENTRY_KEY,
        )

        sql = query._execute_query.call_args.args[0]
        assert "pkg_name LIKE 'ale\\_team/%' ESCAPE '\\'" in sql
        assert "pkg_name <> 'ale_team/EXP1'" in sql
        assert "NOT COALESCE" in sql
        assert "json_extract_scalar(source.user_meta, '$.experiment_id') = 'EXP1'" in sql
        assert "json_array_contains(json_extract(source.user_meta, '$.eln_entry'), 'EXP1')" in sql
        assert "json_extract_scalar(source.user_meta, '$.entry_id') IS NULL" in sql
        assert "SELECT DISTINCT source.pkg_name" in sql
        assert "ORDER BY revision_times.modified_epoch DESC NULLS LAST" in sql
        assert "LIMIT 6" in sql
        package = result["packages"][0]
        assert package.modified_at == "1793181000"
        assert package.message == "instrument output"
        assert package.metadata == {"creator": "A"}

    def test_public_query_returns_requested_page_and_lookahead_state(self):
        query = self._query()
        candidates = [
            Package("catalog.example.com", "lab-bucket", f"ale/pkg-{index}", modified_at=str(20 - index))
            for index in range(11)
        ]
        query._find_related_packages_in_all_buckets = Mock(
            return_value={"packages": candidates, "results": {"errors": {}}}
        )

        result = query.find_related_packages(
            "ale",
            "ale/EXP1",
            "experiment_id",
            "EXP1",
            page_number=1,
            page_size=5,
            array_key=ELN_ENTRY_KEY,
        )

        assert [package.package_name for package in result["packages"]] == [
            f"ale/pkg-{index}" for index in range(5, 10)
        ]
        assert result["has_previous"] is True
        assert result["has_next"] is True

    def test_all_bucket_failures_raise_instead_of_looking_empty(self):
        query = self._query()
        query._list_package_view_buckets = Mock(return_value=["bucket-a", "bucket-b"])
        query._bucketless_worker_count = Mock(return_value=1)
        query._find_related_packages_in_bucket = Mock(side_effect=RuntimeError("Athena denied"))

        with pytest.raises(RuntimeError, match="Every related-package bucket query failed"):
            query._find_related_packages_in_all_buckets(
                "ale",
                "ale/EXP1",
                "experiment_id",
                "EXP1",
                6,
                ELN_ENTRY_KEY,
            )

    def test_partial_bucket_failure_is_returned_with_accessible_rows(self):
        query = self._query()
        query._list_package_view_buckets = Mock(return_value=["bucket-a", "bucket-b"])
        query._bucketless_worker_count = Mock(return_value=1)

        def find(bucket, *_args, **_kwargs):
            if bucket == "bucket-a":
                raise RuntimeError("Athena denied")
            return {
                "packages": [Package("catalog.example.com", bucket, "ale/raw-1", modified_at="20")],
                "results": {"rows": [{"pkg_name": "ale/raw-1"}]},
            }

        query._find_related_packages_in_bucket = Mock(side_effect=find)
        result = query._find_related_packages_in_all_buckets(
            "ale",
            "ale/EXP1",
            "experiment_id",
            "EXP1",
            6,
            ELN_ENTRY_KEY,
        )

        assert [package.package_name for package in result["packages"]] == ["ale/raw-1"]
        assert result["results"]["errors"] == {"bucket-a": "Athena denied"}


@patch("src.package_query.RoleManager")
def test_execute_query_consumes_all_athena_result_pages(mock_role_manager_class):
    athena = Mock()
    athena.start_query_execution.return_value = {"QueryExecutionId": "q-related"}
    athena.get_query_execution.return_value = {"QueryExecution": {"Status": {"State": "SUCCEEDED"}}}
    athena.get_query_results.side_effect = [
        {
            "ResultSet": {
                "Rows": [
                    {"Data": [{"VarCharValue": "pkg_name"}, {"VarCharValue": "message"}]},
                    {"Data": [{"VarCharValue": "ale/pkg-1"}, {"VarCharValue": "one"}]},
                ]
            },
            "NextToken": "page-2",
        },
        {
            "ResultSet": {
                "Rows": [
                    {"Data": [{"VarCharValue": "ale/pkg-2"}, {"VarCharValue": "two"}]},
                ]
            }
        },
    ]
    query = _make_query(mock_role_manager_class, bucket="lab-bucket", athena=athena)

    rows = query._execute_query("SELECT pkg_name, message FROM related")

    assert rows == [
        {"pkg_name": "ale/pkg-1", "message": "one"},
        {"pkg_name": "ale/pkg-2", "message": "two"},
    ]
    assert athena.get_query_results.call_args_list == [
        call(QueryExecutionId="q-related"),
        call(QueryExecutionId="q-related", NextToken="page-2"),
    ]


def test_related_iceberg_query_deduplicates_before_global_limit():
    query = object.__new__(PackageQuery)
    query.iceberg_database = "iceberg_db"

    sql = query._build_related_iceberg_query(
        ["lab-bucket"],
        "ale",
        "ale/EXP1",
        "experiment_id",
        "EXP1",
        6,
        ELN_ENTRY_KEY,
    )

    # Structural: Athena is out of reach, so this pins one row per package before the limit.
    assert "max(r.timestamp) AS modified_at" in sql
    assert "json_extract_scalar(m.metadata, '$.entry_id') IS NULL" in sql
    assert "GROUP BY r.pkg_name, r.top_hash" in sql
    assert sql.index("GROUP BY r.pkg_name, r.top_hash") < sql.index("LIMIT 6")


def test_related_iceberg_union_failure_falls_back_per_bucket():
    query = object.__new__(PackageQuery)
    query.iceberg_database = "iceberg_db"
    query.catalog_url = "catalog.example.com"
    query.logger = Mock()
    query.bucket = ""
    query._list_iceberg_manifest_buckets = Mock(return_value=["bucket-a", "bucket-b"])
    query._bucketless_worker_count = Mock(return_value=1)

    def execute(sql, timeout=30):
        assert timeout == 60
        if "UNION ALL" in sql:
            raise RuntimeError("bucket-a table denied")
        if '"bucket-a_package_revision"' in sql:
            raise RuntimeError("Access denied")
        return [
            {
                "pkg_name": "ale/raw-1",
                "top_hash": "abc",
                "modified_at": "2026-10-28 12:00:00.000",
                "message": "raw output",
                "user_meta": "{}",
                "_src_bucket": "bucket-b",
            }
        ]

    query._execute_query = Mock(side_effect=execute)
    result = query._find_related_packages_in_iceberg(
        "ale",
        "ale/EXP1",
        "experiment_id",
        "EXP1",
        6,
        ELN_ENTRY_KEY,
    )

    assert [(package.bucket, package.package_name) for package in result["packages"]] == [("bucket-b", "ale/raw-1")]
    assert result["results"]["errors"] == {"bucket-a": "Access denied"}
    assert query._execute_query.call_count == 3


def test_related_python_order_matches_sql_tiebreaks_across_page_limits():
    packages = [
        Package("catalog.example.com", "bucket-z", "ale/beta", modified_at="20"),
        Package("catalog.example.com", "bucket-z", "ale/alpha", modified_at="20"),
        Package("catalog.example.com", "bucket-a", "ale/alpha", modified_at="20"),
        Package("catalog.example.com", "bucket-a", "ale/newest", modified_at="21"),
        # Duplicate rows must not consume a result slot.
        Package("catalog.example.com", "bucket-a", "ale/alpha", modified_at="20"),
    ]

    first_limit = PackageQuery._ordered_related_packages(packages, 3)
    next_limit = PackageQuery._ordered_related_packages(packages, 4)

    assert [(package.package_name, package.bucket) for package in first_limit] == [
        ("ale/newest", "bucket-a"),
        ("ale/alpha", "bucket-a"),
        ("ale/alpha", "bucket-z"),
    ]
    assert next_limit[:3] == first_limit
    assert (next_limit[3].package_name, next_limit[3].bucket) == ("ale/beta", "bucket-z")


def test_related_candidates_use_only_configured_bucket_before_pagination():
    query = object.__new__(PackageQuery)
    query.bucket = "editable-bucket"
    query.iceberg_database = ""
    query.stack_database = ""
    query.logger = Mock()
    candidates = [Package("catalog.example.com", "editable-bucket", f"ale/raw-{i}") for i in range(11)]
    query._find_related_packages_in_bucket = Mock(return_value={"packages": candidates, "results": {"errors": {}}})
    query._find_related_packages_in_all_buckets = Mock(side_effect=AssertionError("must not search other buckets"))

    result = query.find_related_packages("ale", "ale/EXP1", "experiment_id", "EXP1", page_number=1)

    assert [p.package_name for p in result["packages"]] == [f"ale/raw-{i}" for i in range(5, 10)]
    assert result["has_next"] is True
    query._find_related_packages_in_bucket.assert_called_once_with(
        "editable-bucket", "ale", "ale/EXP1", "experiment_id", "EXP1", 11, array_key=None
    )


def test_related_iceberg_candidates_use_only_configured_bucket():
    query = object.__new__(PackageQuery)
    query.bucket = "editable-bucket"
    query.iceberg_database = "iceberg_db"
    query.stack_database = ""
    query.catalog_url = "catalog.example.com"
    query.logger = Mock()
    query._list_iceberg_manifest_buckets = Mock(side_effect=AssertionError("must not search other buckets"))
    query._execute_query = Mock(return_value=[])

    result = query.find_related_packages("ale", "ale/EXP1", "experiment_id", "EXP1")

    assert result["packages"] == []
    sql = query._execute_query.call_args.args[0]
    assert '"editable-bucket_package_revision"' in sql
    assert "UNION ALL" not in sql


class TestStackPackageTables:
    """With a stack database, searches read the stack-wide package tables."""

    @staticmethod
    def _query(bucket="", iceberg_database="iceberg_db"):
        query = object.__new__(PackageQuery)
        query.database = "test_db"
        query.catalog_url = "catalog.example.com"
        query.stack_database = "quilt__stack"
        query.iceberg_database = iceberg_database
        query.bucket = bucket
        query.logger = Mock()
        query._list_iceberg_manifest_buckets = Mock(side_effect=AssertionError("must not list Iceberg tables"))
        query._list_package_view_buckets = Mock(side_effect=AssertionError("must not list package views"))
        return query

    @patch("src.package_query.RoleManager")
    def test_stack_database_comes_from_config(self, mock_role_manager_class):
        mock_role_manager_class.return_value._get_or_create_session.return_value = (Mock(), None)
        config = Mock(quilt_write_role_arn="", athena_user_workgroup="wg", quilt_iceberg_database="")
        config.quilt_stack_database = "quilt__stack"

        query = PackageQuery(bucket="", catalog_url="catalog.example.com", database="test_db", config=config)

        assert query.stack_database == "quilt__stack"

    def test_bucketless_unique_search_is_one_query_over_every_registry(self):
        query = self._query()
        query._execute_query = Mock(
            return_value=[
                {
                    "registry": "s3://bucket-b",
                    "pkg_name": "lab/pkg-b",
                    "top_hash": "bbb",
                    "message": "B",
                    "user_meta": '{"Experiment_ID": "EXP-1"}',
                },
                {
                    "registry": "s3://bucket-a",
                    "pkg_name": "lab/pkg-a",
                    "top_hash": "aaa",
                    "message": "A",
                    "user_meta": '{"Experiment_ID": "EXP-1"}',
                },
            ]
        )

        result = query.find_unique_packages("Experiment_ID", "EXP-1")

        assert query._execute_query.call_count == 1
        sql = query._execute_query.call_args.args[0]
        assert '"quilt__stack"."package_tag" t' in sql
        assert '"quilt__stack"."package_manifest" m' in sql
        assert "t.tag_name = 'latest'" in sql
        assert "lower(k) = 'experiment_id'" in sql
        assert "json_extract_scalar(v, '$') = 'EXP-1'" in sql
        assert "t.registry = " not in sql
        assert [(p.bucket, p.package_name) for p in result["packages"]] == [
            ("bucket-a", "lab/pkg-a"),
            ("bucket-b", "lab/pkg-b"),
        ]
        assert result["packages"][0].metadata == {"Experiment_ID": "EXP-1"}
        assert result["results"]["errors"] == {}

    def test_joins_match_registry_as_well_as_top_hash(self):
        """top_hash and pkg_name repeat across buckets, so every join also matches registry."""
        query = self._query()
        query._execute_query = Mock(return_value=[])

        query.find_unique_packages("experiment_id", "EXP-1")
        query.find_related_packages("lab", "lab/EXP-1", "experiment_id", "EXP-1")

        unique_sql, related_sql = (c.args[0] for c in query._execute_query.call_args_list)
        assert "m.registry = t.registry" in unique_sql
        assert "m.registry = t.registry" in related_sql
        assert "latest.registry = revision_times.registry" in related_sql
        assert "GROUP BY r.registry, r.pkg_name, r.top_hash" in related_sql

    def test_with_a_bucket_the_linked_search_reads_its_packages_view(self):
        """The view reads S3 directly, so a canvas redrawn on a push shows the package at once."""
        query = self._query(bucket="lab-bucket")
        query._execute_query = Mock(return_value=[{"pkg_name": "lab/pkg", "top_hash": "h", "user_meta": "{}"}])

        result = query.find_unique_packages("Experiment_ID", "EXP-1")

        sql = query._execute_query.call_args.args[0]
        assert '"test_db"."lab-bucket_packages-view"' in sql
        assert "quilt__stack" not in sql
        assert "json_extract_scalar(user_meta, '$.experiment_id') = 'EXP-1'" in sql
        assert [(p.bucket, p.package_name) for p in result["packages"]] == [("lab-bucket", "lab/pkg")]

    def test_unique_search_keeps_the_per_bucket_limit_and_key_first_order(self):
        query = self._query()
        query._execute_query = Mock(return_value=[])

        query.find_unique_packages("experiment_id", "EXP-1", array_key=ELN_ENTRY_KEY)

        sql = query._execute_query.call_args.args[0]
        assert "PARTITION BY t.registry" in sql
        key_match = (
            "(any_match(map_values(map_filter(TRY_CAST(TRY(json_parse(m.metadata)) AS MAP(VARCHAR, JSON)), "
            "(k, v) -> lower(k) = 'experiment_id')), v -> json_extract_scalar(v, '$') = 'EXP-1'))"
        )
        assert f"ORDER BY CASE WHEN {key_match} THEN 0 ELSE 1 END, t.pkg_name" in sql
        assert "match_rank <= 100" in sql
        assert "lower(k) = 'eln_entry'" in sql
        assert "json_array_contains(v, 'EXP-1')" in sql

    def test_a_package_is_listed_once_per_bucket(self):
        query = self._query()
        row = {"registry": "s3://lab-bucket", "pkg_name": "lab/pkg", "top_hash": "h", "user_meta": "{}"}
        query._execute_query = Mock(return_value=[row, dict(row)])

        result = query.find_unique_packages("experiment_id", "EXP-1")

        assert len(result["packages"]) == 1

    def test_pinned_search_carries_top_hash(self):
        query = self._query()
        row = {"registry": "s3://lab-bucket", "pkg_name": "lab/data", "top_hash": "abc123", "user_meta": "{}"}
        query._execute_query = Mock(return_value=[row])

        assert query.find_unique_packages("experiment_id", "EXP-1", pinned=True)["packages"][0].top_hash == "abc123"
        assert '"quilt__stack"."package_tag"' in query._execute_query.call_args.args[0]
        assert query.find_unique_packages("experiment_id", "EXP-1")["packages"][0].top_hash is None

    def test_related_search_reads_the_stack_tables_newest_first(self):
        query = self._query()
        query._execute_query = Mock(
            return_value=[
                {
                    "registry": "s3://bucket-a",
                    "pkg_name": "ale_team/raw-1",
                    "top_hash": "abc",
                    "message": "instrument output",
                    "user_meta": '{"creator": "A"}',
                    "modified_at": "1793181000",
                }
            ]
        )

        result = query.find_related_packages(
            "ale_team", "ale_team/EXP1", "experiment_id", "EXP1", page_size=5, array_key=ELN_ENTRY_KEY
        )

        assert query._execute_query.call_count == 1
        sql = query._execute_query.call_args.args[0]
        assert '"quilt__stack"."package_revision" r' in sql
        assert "t.pkg_name LIKE 'ale\\_team/%' ESCAPE '\\'" in sql
        assert "t.pkg_name <> 'ale_team/EXP1'" in sql
        assert "NOT COALESCE" in sql
        assert "lower(k) = 'eln_entry'" in sql
        assert "json_array_contains(v, 'EXP1')" in sql
        assert "json_extract_scalar(m.metadata, '$.entry_id') IS NULL" in sql
        assert "ORDER BY revision_times.modified DESC NULLS LAST" in sql
        assert "LIMIT 6" in sql
        assert "'s3://" not in sql
        package = result["packages"][0]
        assert (package.bucket, package.package_name) == ("bucket-a", "ale_team/raw-1")
        assert package.modified_at == "1793181000"
        assert package.message == "instrument output"
        assert package.metadata == {"creator": "A"}

    def test_related_search_with_a_bucket_reads_only_its_registry(self):
        query = self._query(bucket="editable-bucket")
        query._execute_query = Mock(return_value=[])

        query.find_related_packages("ale", "ale/EXP1", "experiment_id", "EXP1")

        sql = query._execute_query.call_args.args[0]
        assert "t.registry = 's3://editable-bucket'" in sql
        assert "r.registry = 's3://editable-bucket'" in sql

    def test_related_search_excludes_linked_packages_by_a_key_in_any_case(self):
        query = self._query()
        query._execute_query = Mock(return_value=[])

        query.find_related_packages("lab", "lab/EXP1", "Experiment_ID", "EXP1", array_key=ELN_ENTRY_KEY)

        sql = query._execute_query.call_args.args[0]
        assert "TRY_CAST(TRY(json_parse(m.metadata)) AS MAP(VARCHAR, JSON))" in sql
        assert "lower(k) = 'experiment_id'" in sql
        assert "lower(k) = 'eln_entry'" in sql
        assert "Experiment_ID" not in sql

    def test_per_bucket_iceberg_tables_are_searched_by_the_key_lowercased(self):
        """The per-bucket tables lowercase every key, so a key configured with capitals still matches."""
        query = self._query()
        query.stack_database = ""
        query._list_iceberg_manifest_buckets = Mock(return_value=["lab-bucket"])
        query._execute_query = Mock(return_value=[])

        query.find_unique_packages("Experiment_ID", "EXP1", array_key=ELN_ENTRY_KEY)

        sql = query._execute_query.call_args.args[0]
        assert '"iceberg_db"."lab-bucket_package_manifest"' in sql
        assert "json_extract_scalar(m.metadata, '$.experiment_id') = 'EXP1'" in sql
        assert "Experiment_ID" not in sql

    def test_related_pages_neither_repeat_nor_skip_packages_written_in_one_second(self):
        """modified_at keeps the revision's full timestamp, so re-sorting a longer prefix keeps the SQL order."""
        query = self._query()
        rows = [  # SQL order: newest first by the full timestamp
            {"registry": "s3://b", "pkg_name": name, "top_hash": name, "user_meta": "{}", "modified_at": ts}
            for name, ts in [
                ("lab/c", "2026-12-01 10:00:00.900000"),
                ("lab/b", "2026-12-01 10:00:00.500000"),
                ("lab/a", "2026-12-01 10:00:00.100000"),
            ]
        ]
        query._execute_query = Mock(side_effect=lambda sql, timeout: rows[: int(sql.split("LIMIT")[-1])])

        shown = [
            package.package_name
            for page in range(3)
            for package in query.find_related_packages("lab", "lab/x", "experiment_id", "X", page, 1)["packages"]
        ]

        sql = query._execute_query.call_args.args[0]
        assert "revision_times.modified AS modified_at" in sql
        assert shown == ["lab/c", "lab/b", "lab/a"]
