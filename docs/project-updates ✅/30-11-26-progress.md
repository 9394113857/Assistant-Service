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

============================================================================================

# Auth Service – Database Constraints Audit

## Step 2: Inspect Primary Keys, Foreign Keys and Unique Constraints

| Detail | Description |
|---|---|
| Project | Angular-Ecommerce |
| Service | Backend Auth Service |
| Database | Auth Service Supabase Database |
| Schema | `public` |
| Tables | `users`, `token_blocklist`, `alembic_version` |
| Purpose | Identify primary keys, foreign keys and unique constraints |
| Operation | Read-only |

### SQL Query

```sql
-- PROJECT  : Angular-Ecommerce
-- SERVICE  : Backend Auth Service
-- DATABASE : Auth Service Supabase Database
-- TABLES   : users, token_blocklist, alembic_version
-- STEP     : 2 - Inspect database constraints
-- PURPOSE  : Identify primary keys, foreign keys and
--            unique constraints and their participating columns.
-- SAFETY   : READ ONLY

SELECT
    tc.table_name,
    tc.constraint_name,
    tc.constraint_type,
    kcu.column_name,
    kcu.ordinal_position,
    ccu.table_name AS referenced_table,
    ccu.column_name AS referenced_column
FROM information_schema.table_constraints AS tc
LEFT JOIN information_schema.key_column_usage AS kcu
    ON tc.constraint_catalog = kcu.constraint_catalog
    AND tc.constraint_schema = kcu.constraint_schema
    AND tc.constraint_name = kcu.constraint_name
    AND tc.table_name = kcu.table_name
LEFT JOIN information_schema.constraint_column_usage AS ccu
    ON tc.constraint_catalog = ccu.constraint_catalog
    AND tc.constraint_schema = ccu.constraint_schema
    AND tc.constraint_name = ccu.constraint_name
    AND ccu.ordinal_position = COALESCE(
        kcu.position_in_unique_constraint,
        kcu.ordinal_position
    )
WHERE
    tc.table_schema = 'public'
    AND tc.table_name IN (
        'users',
        'token_blocklist',
        'alembic_version'
    )
    AND tc.constraint_type IN (
        'PRIMARY KEY',
        'FOREIGN KEY',
        'UNIQUE'
    )
ORDER BY
    tc.table_name,
    tc.constraint_type,
    tc.constraint_name,
    kcu.ordinal_position;
```

### Expected Result

- Primary key columns
- Foreign key relationships, if any
- Unique constraints, if any
- Referenced tables and columns

### Audit Status

- [ ] SQL executed
- [ ] Results reviewed
- [ ] Constraints documented
- [ ] Relationships verified








