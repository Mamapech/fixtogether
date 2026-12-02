DROP TABLE IF EXISTS notifications, case_logs, otp_codes, feedbacks, repair_results, work_orders, ai_reports, damage_reports, technicians, organizations, citizens, users CASCADE;
DROP SEQUENCE IF EXISTS user_seq, org_seq, tech_seq, case_seq, ai_seq, wo_seq, result_seq, feedback_seq;

CREATE SEQUENCE user_seq;
CREATE SEQUENCE org_seq;
CREATE SEQUENCE tech_seq;
CREATE SEQUENCE case_seq;
CREATE SEQUENCE ai_seq;
CREATE SEQUENCE wo_seq;
CREATE SEQUENCE result_seq;
CREATE SEQUENCE feedback_seq;

CREATE TABLE users (
  user_id      VARCHAR(20) PRIMARY KEY DEFAULT 'U' || lpad(nextval('user_seq')::text, 5, '0'),
  username     VARCHAR(50)  NOT NULL UNIQUE,
  password     VARCHAR(255) NOT NULL,
  phone_number VARCHAR(15)  NOT NULL,
  role         VARCHAR(15)  NOT NULL CHECK (role IN ('citizen', 'technician', 'admin')),
  is_active    BOOLEAN      NOT NULL DEFAULT TRUE,
  created_at   TIMESTAMP    NOT NULL DEFAULT now(),
  updated_at   TIMESTAMP
);

CREATE TABLE citizens (
  citizen_id VARCHAR(13)  PRIMARY KEY CHECK (citizen_id ~ '^[0-9]{13}$'),
  user_id    VARCHAR(20)  NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE,
  full_name  VARCHAR(100),
  address    TEXT
);

CREATE TABLE organizations (
  org_id           VARCHAR(20)  PRIMARY KEY DEFAULT 'ORG-' || lpad(nextval('org_seq')::text, 3, '0'),
  user_id          VARCHAR(20)  NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE,
  org_name         VARCHAR(100) NOT NULL,
  responsible_area VARCHAR(150) NOT NULL,
  contact_phone    VARCHAR(20),
  center_lat       DOUBLE PRECISION NOT NULL,
  center_lng       DOUBLE PRECISION NOT NULL,
  radius_km        DOUBLE PRECISION NOT NULL DEFAULT 10
);

CREATE TABLE technicians (
  technician_id VARCHAR(20)  PRIMARY KEY DEFAULT 'TECH-' || lpad(nextval('tech_seq')::text, 3, '0'),
  user_id       VARCHAR(20)  NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE,
  full_name     VARCHAR(100) NOT NULL,
  team_name     VARCHAR(100) NOT NULL,
  org_id        VARCHAR(20)  NOT NULL REFERENCES organizations(org_id),
  work_status   VARCHAR(15)  NOT NULL DEFAULT 'available' CHECK (work_status IN ('available', 'busy'))
);

CREATE TABLE damage_reports (
  case_id       VARCHAR(25)  PRIMARY KEY DEFAULT 'CASE-' || lpad(nextval('case_seq')::text, 4, '0'),
  citizen_id    VARCHAR(13)  NOT NULL REFERENCES citizens(citizen_id),
  org_id        VARCHAR(20)  REFERENCES organizations(org_id),
  damage_image  VARCHAR(255) NOT NULL,
  issue_detail  TEXT,
  voice_url     VARCHAR(255),
  location_text VARCHAR(255),
  latitude      DOUBLE PRECISION NOT NULL,
  longitude     DOUBLE PRECISION NOT NULL,
  report_date   TIMESTAMP    NOT NULL DEFAULT now(),
  case_status   VARCHAR(30)  NOT NULL DEFAULT 'pending_review',
  status_note   TEXT
);

CREATE TABLE ai_reports (
  report_id          VARCHAR(25) PRIMARY KEY DEFAULT 'AI-' || lpad(nextval('ai_seq')::text, 5, '0'),
  case_id            VARCHAR(25) NOT NULL REFERENCES damage_reports(case_id) ON DELETE CASCADE,
  model_version      VARCHAR(50) NOT NULL,
  is_damaged         BOOLEAN     NOT NULL,
  damage_type        VARCHAR(50) NOT NULL,
  severity_level     VARCHAR(20) NOT NULL,
  damage_area_ratio  REAL        NOT NULL DEFAULT 0,
  estimated_budget   DOUBLE PRECISION NOT NULL DEFAULT 0,
  estimated_duration INTEGER     NOT NULL DEFAULT 0,
  confidence_score   REAL        NOT NULL,
  needs_review       BOOLEAN     NOT NULL DEFAULT FALSE,
  description        TEXT,
  recommendation     TEXT,
  probabilities      JSONB,
  heatmap_image      VARCHAR(255),
  evaluated_date     TIMESTAMP   NOT NULL DEFAULT now()
);

CREATE TABLE work_orders (
  work_order_id   VARCHAR(25) PRIMARY KEY DEFAULT 'WO-' || lpad(nextval('wo_seq')::text, 4, '0'),
  case_id         VARCHAR(25) NOT NULL REFERENCES damage_reports(case_id),
  technician_id   VARCHAR(20) NOT NULL REFERENCES technicians(technician_id),
  org_id          VARCHAR(20) NOT NULL REFERENCES organizations(org_id),
  approved_budget DOUBLE PRECISION NOT NULL CHECK (approved_budget >= 0),
  instructions    TEXT,
  repair_status   VARCHAR(30) NOT NULL DEFAULT 'assigned',
  revision_note   TEXT,
  issued_date     TIMESTAMP   NOT NULL DEFAULT now(),
  started_date    TIMESTAMP,
  target_date     DATE
);

CREATE TABLE repair_results (
  result_id       VARCHAR(25)  PRIMARY KEY DEFAULT 'RES-' || lpad(nextval('result_seq')::text, 4, '0'),
  work_order_id   VARCHAR(25)  NOT NULL REFERENCES work_orders(work_order_id),
  repaired_image  VARCHAR(255) NOT NULL,
  completed_date  TIMESTAMP    NOT NULL DEFAULT now(),
  remarks         TEXT,
  is_approved     BOOLEAN,
  inspection_note TEXT,
  inspected_date  TIMESTAMP
);

CREATE TABLE feedbacks (
  feedback_id      VARCHAR(25) PRIMARY KEY DEFAULT 'FB-' || lpad(nextval('feedback_seq')::text, 4, '0'),
  case_id          VARCHAR(25) NOT NULL UNIQUE REFERENCES damage_reports(case_id),
  citizen_id       VARCHAR(13) NOT NULL REFERENCES citizens(citizen_id),
  rating_score     INTEGER     NOT NULL CHECK (rating_score BETWEEN 1 AND 5),
  feedback_comment TEXT,
  feedback_date    TIMESTAMP   NOT NULL DEFAULT now()
);

CREATE TABLE otp_codes (
  user_id    VARCHAR(20) PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
  ref_code   VARCHAR(6)  NOT NULL,
  code_hash  VARCHAR(255) NOT NULL,
  attempts   INTEGER     NOT NULL DEFAULT 0,
  expires_at TIMESTAMP   NOT NULL
);

CREATE TABLE case_logs (
  log_id     SERIAL PRIMARY KEY,
  case_id    VARCHAR(25) NOT NULL REFERENCES damage_reports(case_id) ON DELETE CASCADE,
  status     VARCHAR(30) NOT NULL,
  note       TEXT,
  actor_id   VARCHAR(20) REFERENCES users(user_id),
  created_at TIMESTAMP   NOT NULL DEFAULT now()
);

CREATE TABLE notifications (
  id         SERIAL PRIMARY KEY,
  user_id    VARCHAR(20) NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  case_id    VARCHAR(25),
  message    TEXT        NOT NULL,
  is_read    BOOLEAN     NOT NULL DEFAULT FALSE,
  created_at TIMESTAMP   NOT NULL DEFAULT now()
);

CREATE INDEX idx_reports_status ON damage_reports(case_status);
CREATE INDEX idx_reports_org ON damage_reports(org_id);
CREATE INDEX idx_ai_case ON ai_reports(case_id, evaluated_date DESC);
CREATE INDEX idx_wo_tech ON work_orders(technician_id);
CREATE INDEX idx_logs_case ON case_logs(case_id, created_at);
CREATE INDEX idx_notify_user ON notifications(user_id, is_read);
