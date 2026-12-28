ALTER TABLE app.reviews
 ADD COLUMN category text CHECK(category IN ('numbers','intent','metric','incomplete','refusal','other')),
 ADD COLUMN decision text NOT NULL DEFAULT 'pending' CHECK(decision IN ('pending','confirmed','corrected','dismissed')),
 ADD COLUMN correction text,
 ADD COLUMN decided_at timestamptz,
 ADD CONSTRAINT review_resolution CHECK (
   (decision='pending')=(decided_at IS NULL) AND
   CASE WHEN decision='corrected' THEN correction IS NOT NULL AND length(btrim(correction)) BETWEEN 1 AND 2000 ELSE correction IS NULL END
 );

CREATE FUNCTION app.submit_feedback(uuid,text,boolean,text,text) RETURNS boolean
LANGUAGE SQL SECURITY DEFINER SET search_path = pg_catalog AS $body$
 WITH saved AS (
 INSERT INTO app.reviews(run_id,helpful,category,comment)
 SELECT r.run_id,$3,$4,$5 FROM app.runs r
 WHERE r.run_id=$1 AND r.browser_hash=$2 AND r.created_at >= now()-interval '30 days'
 AND $3=($4 IS NULL) AND coalesce(length($5),0)<=400
 ON CONFLICT DO NOTHING RETURNING 1
 )
 SELECT EXISTS(SELECT FROM saved)
$body$;
REVOKE ALL ON FUNCTION app.submit_feedback(uuid,text,boolean,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.submit_feedback(uuid,text,boolean,text,text) TO app_writer;

CREATE VIEW app.feedback_queue AS
 SELECT f.run_id, f.reviewed_at AS submitted_at, f.helpful, f.category, f.comment,
 r.question,r.sql_text,r.status,r.model,r.error_code
 FROM app.reviews f JOIN app.runs r USING(run_id)
 WHERE f.decision='pending' AND r.created_at >= now()-interval '30 days';
REVOKE ALL ON app.feedback_queue FROM PUBLIC,app_writer;
