-- Migration 001: Initial schema setup marker.
-- Full authoritative DDL resides in src/database/schema.sql and reporting views in sql/04_reporting_views.sql.
SELECT '001_init_applied' AS migration_status;
