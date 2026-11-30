/* ============================================================================
   AURIX - read-only database user (Azure SQL Database)
   HOW TO RUN
   1. Connect to the TARGET database (not master) as an admin / db_owner.
   2. Paste the password into @pwd below. Change @user only if you want another name.
   3. Run the whole script once. Safe to re-run (a re-run resets the password).
   4. Do NOT save or commit this file with the real password in it.
   ============================================================================ */
DECLARE @user sysname       = N'aurix_reader';
DECLARE @pwd  nvarchar(128) = N'PASTE_PASSWORD_HERE';
SET NOCOUNT ON;
DECLARE @sql nvarchar(max);

IF @pwd = N'PASTE_PASSWORD_HERE' OR LEN(@pwd) < 12
BEGIN
    THROW 50001, N'Paste a strong password (12+ chars: upper, lower, digit, symbol) into @pwd first.', 1;
END;

IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = @user)
    SET @sql = N'CREATE USER ' + QUOTENAME(@user) + N' WITH PASSWORD = ' + QUOTENAME(@pwd, N'''') + N';';
ELSE
    SET @sql = N'ALTER USER '  + QUOTENAME(@user) + N' WITH PASSWORD = ' + QUOTENAME(@pwd, N'''') + N';';
EXEC (@sql);

SET @sql = N'ALTER ROLE db_datareader     ADD MEMBER ' + QUOTENAME(@user) + N';'
         + N'ALTER ROLE db_denydatawriter ADD MEMBER ' + QUOTENAME(@user) + N';'
         + N'GRANT VIEW DATABASE STATE TO '            + QUOTENAME(@user) + N';';
EXEC (@sql);

SET @sql = NULL;
SELECT @sql = STRING_AGG(CONVERT(nvarchar(max),
              N'DENY EXECUTE ON SCHEMA::' + QUOTENAME(s.name) + N' TO ' + QUOTENAME(@user) + N';'), N'')
FROM sys.schemas s
WHERE s.schema_id < 16384 AND s.name NOT IN (N'sys', N'INFORMATION_SCHEMA');
IF @sql IS NOT NULL EXEC (@sql);

SELECT u.name AS user_name, r.name AS role_name
FROM sys.database_role_members m
JOIN sys.database_principals r ON r.principal_id = m.role_principal_id
JOIN sys.database_principals u ON u.principal_id = m.member_principal_id
WHERE u.name = @user;

SELECT p.state_desc, p.permission_name,
       CASE p.class WHEN 3 THEN SCHEMA_NAME(p.major_id) ELSE N'(database)' END AS scope
FROM sys.database_permissions p
WHERE p.grantee_principal_id = DATABASE_PRINCIPAL_ID(@user)
ORDER BY p.state_desc, p.permission_name;

SELECT COUNT(*) AS total_tables FROM sys.tables;
