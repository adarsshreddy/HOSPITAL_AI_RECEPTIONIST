from sqlalchemy import text
from database.connection import engine

try:
    with engine.connect() as connection:
        result = connection.execute(text("SELECT DATABASE()"))
        database_name = result.scalar()

        print("MySQL connection successful!")
        print("Connected database:", database_name)

except Exception as e:
    print("MySQL connection failed!")
    print("Error:", e)