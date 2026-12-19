CREATE INDEX runs_browser_time ON app.runs(browser_hash, created_at DESC, run_id DESC);
CREATE FUNCTION app.recent_runs(text)
RETURNS TABLE (run_id uuid, created_at timestamptz, question text, status text,
               model text, tokens integer, latency_ms integer, retries integer,
               error_code text, steps jsonb)
LANGUAGE SQL STABLE SECURITY DEFINER SET search_path = pg_catalog AS
'SELECT r.run_id, r.created_at, r.question, r.status, r.model, r.tokens,
        r.latency_ms, r.retries, r.error_code,
        COALESCE((SELECT jsonb_agg(jsonb_build_object(
            ''stage'', s.stage, ''outcome'', s.outcome, ''latency_ms'', s.latency_ms
        ) ORDER BY s.position) FROM app.steps s WHERE s.run_id=r.run_id), ''[]''::jsonb)
 FROM app.runs r
 WHERE r.browser_hash=$1 AND r.created_at >= now() - interval ''30 days''
 ORDER BY r.created_at DESC, r.run_id DESC LIMIT 100';
REVOKE ALL ON FUNCTION app.recent_runs(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.recent_runs(text) TO app_writer;
