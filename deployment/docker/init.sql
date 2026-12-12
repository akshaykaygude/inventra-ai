\getenv app_password APP_PASSWORD
CREATE ROLE inventra LOGIN PASSWORD :'app_password';
ALTER DATABASE inventra OWNER TO inventra;
CREATE EXTENSION IF NOT EXISTS vector;
