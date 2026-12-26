-- ============================================================
--  CineReserve - MySQL 8.4 database setup script
--  Run as a MySQL administrator:
--      mysql -u root -p < database/setup.sql
--  (For the project-local server started by scripts/start_mysql.ps1
--   the root user has an empty password: mysql -u root -h 127.0.0.1 < database/setup.sql)
-- ============================================================

-- 1. Application database
CREATE DATABASE IF NOT EXISTS `cinereserve`
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

-- 2. Dedicated application user (used by Django in backend/.env)
CREATE USER IF NOT EXISTS 'cinereserve'@'localhost' IDENTIFIED BY 'cinereserve123';
CREATE USER IF NOT EXISTS 'cinereserve'@'127.0.0.1' IDENTIFIED BY 'cinereserve123';

-- 3. Privileges: application database + test database (Django's test runner creates `test_cinereserve`)
GRANT ALL PRIVILEGES ON `cinereserve`.* TO 'cinereserve'@'localhost';
GRANT ALL PRIVILEGES ON `cinereserve`.* TO 'cinereserve'@'127.0.0.1';
GRANT ALL PRIVILEGES ON `test_cinereserve`.* TO 'cinereserve'@'localhost';
GRANT ALL PRIVILEGES ON `test_cinereserve`.* TO 'cinereserve'@'127.0.0.1';
FLUSH PRIVILEGES;

-- 4. Verify
SELECT SCHEMA_NAME AS database_name, DEFAULT_CHARACTER_SET_NAME AS charset, DEFAULT_COLLATION_NAME AS collation
FROM information_schema.SCHEMATA
WHERE SCHEMA_NAME = 'cinereserve';

-- NOTE: Tables are created by Django migrations (python manage.py migrate).
--       The schema itself is defined in backend/cinema/migrations/0001_initial.py.
