import pymysql.cursors
import sqlite3
import os
from dotenv import load_dotenv # To load MySQL credentials from .env

# Load environment variables from .env file (assuming you have one for MySQL)
load_dotenv()

# --- MySQL Configuration (Update as needed) ---
MYSQL_HOST = os.getenv('MYSQL_HOST')
MYSQL_USER = os.getenv('MYSQL_USER')
MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD')
MYSQL_DB = os.getenv('MYSQL_DB')

# --- SQLite Configuration ---
SQLITE_DB_FILE = 'book_app.sqlite'

# --- MySQL to SQLite Type Mapping ---
# This is a basic mapping. You might need to adjust for specific complex types.
MYSQL_TO_SQLITE_TYPE_MAP = {
    'int': 'INTEGER',
    'varchar': 'TEXT',
    'text': 'TEXT',
    'boolean': 'INTEGER', # SQLite stores boolean as 0 or 1
    'timestamp': 'TEXT',  # Store as ISO8601 string
    'datetime': 'TEXT',   # Store as ISO8601 string
    'date': 'TEXT',       # Store as ISO8601 string
    'float': 'REAL',
    'double': 'REAL',
    'decimal': 'REAL',
    'blob': 'BLOB',
    # Add other types if needed
}

def map_mysql_type_to_sqlite(mysql_type):
    """Maps a MySQL column type string to a SQLite type affinity."""
    # Check for basic types first
    for mysql_key, sqlite_type in MYSQL_TO_SQLITE_TYPE_MAP.items():
        if mysql_type.lower().startswith(mysql_key):
            return sqlite_type
    # Fallback for potentially unrecognized types
    print(f"Warning: Unmapped MySQL type: {mysql_type}. Defaulting to TEXT.")
    return 'TEXT'

def get_mysql_schema(mysql_cursor, table_name):
    """Fetches schema details for a given MySQL table."""
    schema = []
    try:
        # Use DESCRIBE table to get column details
        mysql_cursor.execute(f"DESCRIBE `{table_name}`")
        columns = mysql_cursor.fetchall()
        for col in columns:
            col_info = {
                'Field': col['Field'],
                'Type': col['Type'],
                'Null': col['Null'],
                'Key': col['Key'],
                'Default': col['Default'],
                'Extra': col['Extra'],
            }
            schema.append(col_info)
        return schema
    except Exception as e:
        print(f"Error fetching schema for table {table_name}: {e}")
        return None

def create_sqlite_table(sqlite_cursor, table_name, mysql_schema):
    """Translates MySQL schema to SQLite CREATE TABLE statement and executes it."""
    if not mysql_schema:
        print(f"No schema provided for {table_name}.")
        return False

    columns_sql = []
    primary_key_col = None
    auto_increment = False

    for col in mysql_schema:
        col_name = col['Field']
        mysql_type = col['Type']
        sqlite_type = map_mysql_type_to_sqlite(mysql_type)
        null_constraint = 'NOT NULL' if col['Null'].upper() == 'NO' else ''
        default_value = f"DEFAULT {col['Default']}" if col['Default'] is not None else ''
        extra = col['Extra']

        column_definition = f"`{col_name}` {sqlite_type}"

        # Handle Primary Key and Auto-Increment
        if col['Key'] == 'PRI':
            primary_key_col = col_name
            # In SQLite, an INTEGER PRIMARY KEY column is automatically AUTOINCREMENT
            # No need to add NOT NULL explicitly for primary key
            column_definition = f"`{col_name}` INTEGER PRIMARY KEY"
            if 'auto_increment' in extra.lower() and sqlite_type == 'INTEGER':
                 column_definition += ' AUTOINCREMENT'
                 auto_increment = True # Note: Only one PK can be AUTOINCREMENT

        # Add other constraints (if not handled by PK/AUTOINCREMENT)
        if not primary_key_col or col_name != primary_key_col:
             if null_constraint:
                 column_definition += f" {null_constraint}"
             if default_value:
                 column_definition += f" {default_value}"

        columns_sql.append(column_definition)

    # Add primary key constraint if it wasn't an INTEGER PK
    # Note: SQLite strongly recommends INTEGER PRIMARY KEY for auto-increment behavior
    # This part is more complex for composite or non-integer PKs, simplifying for this example
    # Assuming simple single column PKs based on the schema provided earlier.
    # If primary_key_col is not None and not auto_increment:
    #    columns_sql.append(f"PRIMARY KEY (`{primary_key_col}`)")


    create_table_sql = f"CREATE TABLE `{table_name}` (\n    " + ",\n    ".join(columns_sql) + "\n);"
    print(f"Creating table `{table_name}` with SQL:\n{create_table_sql}\n")

    try:
        sqlite_cursor.execute(create_table_sql)
        return True
    except sqlite3.Error as e:
        print(f"Error creating table {table_name} in SQLite: {e}")
        return False

def migrate_data(mysql_cursor, sqlite_cursor, table_name):
    """Fetches data from MySQL and inserts into SQLite."""
    print(f"Migrating data for table `{table_name}`...")
    try:
        mysql_cursor.execute(f"SELECT * FROM `{table_name}`")
        rows = mysql_cursor.fetchall() # Fetch all rows

        if not rows:
            print(f"No data found in `{table_name}`.")
            return

        # Get column names from MySQL cursor description
        mysql_column_names = [desc[0] for desc in mysql_cursor.description]

        # Construct the INSERT statement
        placeholders = ', '.join(['?'] * len(mysql_column_names))
        insert_sql = f"INSERT INTO `{table_name}` (`{'`, `'.join(mysql_column_names)}`) VALUES ({placeholders})"

        # Prepare data for SQLite insertion
        # Convert timestamps/datetimes if necessary (optional, sqlite handles text)
        # SQLite will handle basic conversions like INT to TEXT if affinity allows

        # Execute insert in batches for potentially better performance (optional)
        # For simplicity, we'll do one execute_many for all rows fetched
        sqlite_cursor.executemany(insert_sql, [tuple(row.values()) for row in rows])
        print(f"Migrated {len(rows)} rows into `{table_name}`.")

    except Exception as e:
        print(f"Error migrating data for table {table_name}: {e}")
        # Depending on error, you might want to rollback the SQLite transaction

def main():
    mysql_conn = None
    sqlite_conn = None

    try:
        # 1. Connect to MySQL
        print("Connecting to MySQL...")
        mysql_conn = pymysql.connect(
            host=MYSQL_HOST,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            database=MYSQL_DB,
            cursorclass=pymysql.cursors.DictCursor # Fetch rows as dictionaries
        )
        mysql_cursor = mysql_conn.cursor()
        print("MySQL connected.")

        # 2. Connect to/Create SQLite database
        # If the file exists, it will connect to it. If not, it will create it.
        print(f"Connecting to SQLite database file: {SQLITE_DB_FILE}")
        sqlite_conn = sqlite3.connect(SQLITE_DB_FILE)
        sqlite_cursor = sqlite_conn.cursor()
        print("SQLite connected.")

        # Enable foreign key constraints in SQLite (optional, good practice)
        sqlite_cursor.execute("PRAGMA foreign_keys = ON;")

        # 3. Get list of tables from MySQL
        # You might want to limit this to specific tables if you don't need all
        tables_to_migrate = ['users', 'books'] # Specify the tables you need

        # Check if tables exist in MySQL
        mysql_cursor.execute("SHOW TABLES")
        all_mysql_tables = [row[0] for row in mysql_cursor.fetchall()] # Fetch column 0 of each row

        for table_name in tables_to_migrate:
            if table_name not in all_mysql_tables:
                 print(f"Warning: Table '{table_name}' not found in MySQL database. Skipping.")
                 continue

            # 4. Get MySQL schema and create SQLite table
            print(f"\nProcessing table: `{table_name}`")
            mysql_schema = get_mysql_schema(mysql_cursor, table_name)
            if mysql_schema:
                # Drop table in SQLite if it exists (for clean migration)
                try:
                    sqlite_cursor.execute(f"DROP TABLE IF EXISTS `{table_name}`")
                    print(f"Dropped existing SQLite table `{table_name}` (if any).")
                except sqlite3.Error as e:
                    print(f"Error dropping table {table_name} in SQLite: {e}")
                    continue # Skip to next table

                if create_sqlite_table(sqlite_cursor, table_name, mysql_schema):
                    # 5. Migrate data
                    migrate_data(mysql_cursor, sqlite_cursor, table_name)
                else:
                    print(f"Failed to create SQLite table for {table_name}. Skipping data migration.")
            else:
                print(f"Could not retrieve schema for {table_name}. Skipping.")

        # 6. Commit changes to SQLite
        sqlite_conn.commit()
        print("\nMigration complete. Changes committed to SQLite.")

    except pymysql.Error as e:
        print(f"MySQL Connection Error: {e}")
    except sqlite3.Error as e:
        print(f"SQLite Error: {e}")
        if sqlite_conn:
            sqlite_conn.rollback() # Rollback any partial changes
            print("SQLite transaction rolled back due to error.")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
    finally:
        # 7. Close connections
        if mysql_conn:
            mysql_conn.close()
            print("MySQL connection closed.")
        if sqlite_conn:
            sqlite_conn.close()
            print("SQLite connection closed.")

if __name__ == "__main__":
    main()