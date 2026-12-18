from hr_assistant.database.connection import connect
c=connect()
for name,sql in c.execute("SELECT name,sql FROM sqlite_master WHERE type IN ('table','view') ORDER BY type,name"):
 print(name,sql)
