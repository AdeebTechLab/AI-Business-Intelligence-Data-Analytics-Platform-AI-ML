# Database notes

MongoDB is the only database in this project.

Collections:

- users: name, unique email, bcrypt password hash, token version
- organizations: name, creator, created date
- organization_members: organization, user, role; unique per pair
- audit_logs: action, actor, organization, target, created date
- data_sources: organization, name, original filename, file type, row and
  column counts, data profile with detected column roles, uploader, status
- dataset_rows: organization, source, row index, and the row itself as a
  document with JSON-safe values and ISO date strings

- conversations: organization, user, data source, title, timestamps
- messages: organization, conversation, role, content, and for analyst
  answers the intent, plan, chart, table, calculation context, engine
- agent_execution_logs: organization, user, source, question, intent,
  plan, status, latency in milliseconds, engine, created date

- reports: organization, creator, data source, report type, title,
  period, metrics snapshot, sections, monthly trend, top products,
  forecast snapshot (for forecast reports), calculation context,
  created date. Exports render from this snapshot.

Later phases add dashboard settings and analytics jobs.
Every tenant-owned record carries its organization id, and every query
filters by it, so one organization can never read another's data.
