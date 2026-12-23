SELECT 'CREATE DATABASE travel_test_db'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'travel_test_db')\gexec
