from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from passlib.context import CryptContext
import jwt
import os
import logging
from datetime import datetime, timedelta, timezone
from src.db.database import get_db
from src.models.user import UserDB

logger = logging.getLogger(__name__)
SECRET_KEY = os.getenv("SECRET_KEY", "dev_change_me_to_a_long_secret_key_min_32_chars___________")
ALGORITHM  = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 10000000

# Use a PBKDF2-based scheme to avoid depending on native bcrypt installation
# PBKDF2 doesn't have the 72-byte input limit and is widely available.
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")
if len(SECRET_KEY.encode("utf-8")) < 32:
    logger.warning(
        "JWT secret key is shorter than 32 bytes; consider setting a longer SECRET_KEY env var for HS256 per RFC7518"
    )

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Không thể xác thực thông tin (Token không hợp lệ hoặc đã hết hạn)",
        headers={"WWW-Authenticate": "Bearer"}
    )
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
        
    except jwt.PyJWTError:
        raise credentials_exception
    
    user = db.query(UserDB).filter(UserDB.username == username).first()
    if user is None:
        raise credentials_exception
    
    return user

def require_admin(current_user: UserDB = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_UNAUTHORIZED,
            detail="Bạn không có quyền truy cập (Cần quyền admin)"
        )
    
    return current_user
