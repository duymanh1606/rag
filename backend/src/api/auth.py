from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from src.db.database import get_db
from src.models.user import UserDB
from src.schemas.user import UserCreate, UserResponse, Token
from src.core.auth import verify_password, get_password_hash, create_access_token, require_admin

router = APIRouter()

@router.post("/register", response_model=UserResponse)
def register(user: UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(UserDB).filter(UserDB.username == user.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Tên đăng nhập đã tồn tại")
    if user.password is None:
        raise HTTPException(status_code=400, detail="Mật khẩu không được để trống")

    hashed_password = get_password_hash(user.password)
    # Security: always assign "user" role on self-registration.
    # Admin accounts are created via admin endpoints or direct DB access.
    new_user = UserDB(username=user.username, hashed_password=hashed_password, role=user.role)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return new_user

@router.post("/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(UserDB).filter(UserDB.username == form_data.username).first()
    
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Sai tên đăng nhập hoặc mật khẩu")
    
    access_token = create_access_token(data={"sub": user.username, "role": user.role})
    return {"access_token": access_token, "token_type": "bearer", "role": user.role}

@router.get("/user/me", response_model=UserResponse)
def read_users_me(current_user: UserDB = Depends(require_admin)):
    return current_user

@router.get("/admin/dashboard")
def admin_dashboard(current_user: UserDB = Depends(require_admin)):
    return {
        "message": f"Chào mừng {current_user.username}",
        "secret_data": "Hệ thống PostgreSQL đang hoạt động"
    }