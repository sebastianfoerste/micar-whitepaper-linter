create table lint_runs (
  id text primary key,
  owner_sub text not null,
  title text not null,
  whitepaper_type text not null,
  draft_format text not null,
  regime text not null default '',
  summary_pass integer not null,
  summary_review integer not null,
  summary_missing integer not null,
  summary_blockers integer not null,
  report_json text not null,
  report_text text not null,
  draft_text text,
  created_at timestamptz not null default now()
);

create index lint_runs_owner_created_idx on lint_runs (owner_sub, created_at desc);
