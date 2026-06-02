import argparse
from sqlalchemy.orm import Session
from api.db.database import SessionLocal
from api.v1.models.user import User, SystemRole

def make_admin(email: str):
    db: Session = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            print(f"User with email '{email}' not found.")
            return

        user.system_role = SystemRole.admin
        db.commit()
        print(f"Successfully promoted '{email}' to admin!")
    finally:
        db.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Promote a user to admin.")
    parser.add_argument("email", type=str, help="Email address of the user to promote.")
    args = parser.parse_args()
    make_admin(args.email)
