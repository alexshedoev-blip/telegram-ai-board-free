# Telegram AI Board Free V2

Version 2 adds separate persistent memory for each project.

Upgrade: replace files in the same GitHub repository and commit. Railway should deploy automatically. Existing PostgreSQL data is preserved because the schema uses CREATE TABLE IF NOT EXISTS and ALTER TABLE ... ADD COLUMN IF NOT EXISTS.

Commands:
/projects
/project_new Mongolia Solar 100 MW
/project_open Mongolia Solar 100 MW
/project_info
/project_update country=Mongolia
/project_update sector=Solar PV
/project_update capacity_mw=100
/project_update capex=65000000
/project_update currency=USD
/project_update ppa_term=15 years
/project_update status=development
/project_update notes=Grid study pending
/project_close
