from app.database import Base, engine
from app import models


def create_tables():
    try:
        Base.metadata.create_all(bind=engine)

        print("Database tables created successfully!")

        for table_name in Base.metadata.tables:
            print(f"Created/verified: {table_name}")

    except Exception as error:
        print("Database initialization failed!")
        print(f"Error: {error}")
        raise


if __name__ == "__main__":
    create_tables()
