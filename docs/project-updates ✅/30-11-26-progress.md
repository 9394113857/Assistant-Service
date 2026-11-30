# Auth Service – Database Tables and Columns Audit

## Step 1: Inspect Existing Database Tables and Columns

| Detail    | Description                                         |
| --------- | --------------------------------------------------- |
| Project   | Angular-Ecommerce                                   |
| Service   | Backend Auth Service                                |
| Database  | Auth Service Supabase Database                      |
| Schema    | `public`                                            |
| Tables    | All existing public tables                          |
| Purpose   | Discover existing database tables and their columns |
| Operation | Read-only                                           |

### SQL Query

```sql
-- PROJECT  : Angular-Ecommerce
-- SERVICE  : Backend Auth Service
-- DATABASE : Auth Service Supabase Database
-- SCHEMA   : public
-- STEP     : 1 - Inspect all existing tables and columns
-- PURPOSE  : Discover table names, columns, data types,
--            nullable settings and default values.
-- SAFETY   : READ ONLY

SELECT
    table_schema,
    table_name,
    ordinal_position,
    column_name,
    data_type,
    is_nullable,
    column_default
FROM information_schema.columns
WHERE table_schema = 'public'
ORDER BY
    table_name,
    ordinal_position;
```

### Expected Result

- Existing public table names
- Columns available in each table
- Column data types
- Nullable settings
- Default values

### Audit Status

- [ ] SQL executed
- [ ] Results reviewed
- [ ] Existing schema documented
- [ ] Next audit step approved
