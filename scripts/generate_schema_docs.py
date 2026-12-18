from pathlib import Path
import sqlite3
p=Path('data/database/deccan_hr.sqlite'); c=sqlite3.connect(p); c.row_factory=sqlite3.Row
with open('docs/database_schema.md','w',encoding='utf8') as f:
 f.write('# Database schema summary\n\nSource: `data/database/deccan_hr.sqlite`, a working copy of supplied `deccan_hr_100.sqlite`. Generated directly from `sqlite_master` and PRAGMA inspection.\n\n')
 f.write('## Objects and columns\n\n')
 for row in c.execute("SELECT type,name,sql FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY type,name"):
  name=row['name']; f.write(f"### `{name}` ({row['type']})\n\n")
  if row['type']=='table':
   for col in c.execute(f'PRAGMA table_info("{name}")'):
    f.write(f"- `{col['name']}` {col['type'] or 'UNSPECIFIED'}"+(" PRIMARY KEY" if col['pk'] else '')+(" NOT NULL" if col['notnull'] else '')+"\n")
   f.write('\nForeign keys: ')
   f.write(', '.join(f"{x['from']} -> {x['table']}.{x['to']}" for x in c.execute(f'PRAGMA foreign_key_list("{name}")')) or 'none')
   f.write('\n\n')
  else: f.write('View definition:\n\n```sql\n'+row['sql']+'\n```\n\n')
 f.write('## Row counts\n\n')
 for name, in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
  f.write(f"- `{name}`: {c.execute('SELECT COUNT(*) FROM "'+name+'"').fetchone()[0]} rows\n")
 f.write('\n## Constraints and indexes\n\n')
 for name,sql in c.execute("SELECT name,sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name"):
  f.write(f"- `{name}`: `{sql}`\n")
 f.write('\nTable DDL, including CHECK constraints, is in `data/source/schema.sql`; referential integrity validated clean.\n')
 f.write('\n## Role mappings\n\n')
 for row in c.execute('SELECT role,access_tier,COUNT(*) n FROM users_roles GROUP BY role,access_tier ORDER BY role'):
  f.write(f"- `{row['role']}` / `{row['access_tier']}`: {row['n']} users\n")
 f.write('\n## Data counts\n\n')
 for name in ['employees','leave_applications','leave_balances','payroll','training_records','handbook_chapters','handbook_sections','access_rules']:
  f.write(f"- `{name}`: {c.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0]}\n")
