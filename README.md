
# Telegram AI Board Free V3 — Documents

V3 adds project documents.

Supported:
- PDF
- DOCX
- XLSX
- TXT
- CSV

## Upgrade
Replace files in the SAME GitHub repository and commit.
Do not delete Railway variables or PostgreSQL.

Add two optional Railway variables:
MAX_FILE_MB=15
DOC_CONTEXT_CHARS=12000

Railway redeploys automatically.

## Use
1. Open a project:
   /project_open Mongolia Solar 100 MW
2. Send a PDF/DOCX/XLSX/TXT/CSV as a Telegram file.
3. Bot extracts text and stores it in PostgreSQL.
4. Ask normal questions about the project/document.
5. /documents lists stored docs.
6. /document_delete 3 deletes document ID 3.

The bot uses simple PostgreSQL text ranking and injects up to several document excerpts into the AI context.
This is an MVP retrieval system, not yet full vector RAG.
