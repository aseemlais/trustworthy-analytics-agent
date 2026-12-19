CREATE ROLE app_writer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
CREATE SCHEMA app;
REVOKE ALL ON SCHEMA app FROM PUBLIC;
CREATE TABLE app.runs (
    run_id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    browser_hash text NOT NULL,
    question text NOT NULL,
    sql_text text,
    status text NOT NULL,
    model text,
    tokens integer NOT NULL,
    latency_ms integer NOT NULL,
    retries integer NOT NULL,
    error_code text
);
CREATE INDEX runs_created ON app.runs(created_at);
CREATE TABLE app.steps (
    run_id uuid REFERENCES app.runs ON DELETE CASCADE,
    position integer,
    stage text NOT NULL,
    latency_ms integer NOT NULL,
    outcome text NOT NULL,
    PRIMARY KEY (run_id, position)
);
CREATE TABLE app.reviews (
    run_id uuid PRIMARY KEY REFERENCES app.runs ON DELETE CASCADE,
    reviewed_at timestamptz NOT NULL DEFAULT now(),
    helpful boolean NOT NULL,
    comment text
);
REVOKE ALL ON ALL TABLES IN SCHEMA app FROM PUBLIC;
GRANT USAGE ON SCHEMA app TO app_writer;
GRANT INSERT (run_id,browser_hash,question,sql_text,status,model,tokens,latency_ms,retries,error_code) ON app.runs TO app_writer;
GRANT INSERT ON app.steps TO app_writer;
CREATE FUNCTION app.expire_runs() RETURNS void LANGUAGE SQL SECURITY DEFINER SET search_path = pg_catalog AS
'DELETE FROM app.runs WHERE created_at < now() - interval ''30 days''';
CREATE FUNCTION app.summary(uuid,text) RETURNS TABLE (run_id uuid,status text,model text,tokens integer,latency_ms integer)
LANGUAGE SQL STABLE SECURITY DEFINER SET search_path = pg_catalog AS
'SELECT r.run_id,r.status,r.model,r.tokens,r.latency_ms FROM app.runs r
 WHERE r.run_id=$1 AND r.browser_hash=$2 AND r.created_at >= now() - interval ''30 days''';
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA app FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.expire_runs(), app.summary(uuid,text) TO app_writer;
