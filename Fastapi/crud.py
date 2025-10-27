from fastapi import FastAPI, HTTPException, Depends
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, Numeric
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from datetime import datetime
from pydantic import BaseModel
from typing import Optional, List
import os

app = FastAPI(title="Ecommerce Payment API")

# Database setup - LOCAL DATABASE
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'ecom.db')

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Models - NO FOREIGN KEYS (since tables are in different databases)
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=False)
    email = Column(String, nullable=False, unique=True)

class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    price = Column(Numeric(10,2), nullable=False)

class ShippingAddress(Base):
    __tablename__ = "shipping_addresses"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True)  # No FK - just stores the ID
    shipping_full_name = Column(String, nullable=False)
    shipping_email = Column(String, nullable=False)
    shipping_address1 = Column(String, nullable=False)
    shipping_address2 = Column(String, nullable=True)
    shipping_city = Column(String, nullable=False)
    shipping_state = Column(String, nullable=True)
    shipping_zipcode = Column(String, nullable=True)
    shipping_country = Column(String, nullable=False)

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True)  # No FK - just stores the ID
    full_name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    shipping_address = Column(String, nullable=False)
    amount_paid = Column(Numeric(10,2), nullable=False)
    date_ordered = Column(DateTime, default=datetime.utcnow)
    shipped = Column(Boolean, default=False)
    date_shipped = Column(DateTime, nullable=True)

class OrderItem(Base):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, nullable=False)  # No FK
    product_id = Column(Integer, nullable=False)  # No FK
    user_id = Column(Integer, nullable=True)  # No FK
    quantity = Column(Integer, default=1)
    price = Column(Numeric(10,2), nullable=False)

class CartItemDB(Base):
    __tablename__ = "cart_items"
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, nullable=False)  # No FK - just stores the ID
    user_id = Column(Integer, nullable=True)  # No FK - just stores the ID
    quantity = Column(Integer, default=1)

# Create tables
Base.metadata.create_all(bind=engine)

print(f"✅ Database location: {DB_PATH}")
print(f"✅ Database exists: {os.path.exists(DB_PATH)}")

# Pydantic Schemas
class ShippingAddressCreate(BaseModel):
    user_id: Optional[int] = None
    shipping_full_name: str
    shipping_email: str
    shipping_address1: str
    shipping_address2: Optional[str] = None
    shipping_city: str
    shipping_state: Optional[str] = None
    shipping_zipcode: Optional[str] = None
    shipping_country: str

class ShippingAddressResponse(ShippingAddressCreate):
    id: int
    class Config:
        from_attributes = True

class OrderCreate(BaseModel):
    user_id: Optional[int] = None
    full_name: str
    email: str
    shipping_address: str
    amount_paid: float
    shipped: bool = False

class OrderResponse(OrderCreate):
    id: int
    date_ordered: datetime
    date_shipped: Optional[datetime] = None
    class Config:
        from_attributes = True

class CartItemBase(BaseModel):
    product_id: int
    user_id: Optional[int] = None
    quantity: int

class CartItemResponse(CartItemBase):
    id: int
    class Config:
        from_attributes = True

# DB dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Shipping CRUD
@app.post("/shipping_addresses/", response_model=ShippingAddressResponse)
def create_shipping_address(address: ShippingAddressCreate, db: Session = Depends(get_db)):
    new_address = ShippingAddress(**address.dict())
    db.add(new_address)
    db.commit()
    db.refresh(new_address)
    return new_address

@app.get("/shipping_addresses/{address_id}", response_model=ShippingAddressResponse)
def get_shipping_address(address_id: int, db: Session = Depends(get_db)):
    address = db.query(ShippingAddress).filter(ShippingAddress.id == address_id).first()
    if not address:
        raise HTTPException(status_code=404, detail="Shipping address not found")
    return address

@app.get("/shipping_addresses/", response_model=List[ShippingAddressResponse])
def get_all_shipping_addresses(db: Session = Depends(get_db)):
    return db.query(ShippingAddress).all()

@app.put("/shipping_addresses/{address_id}", response_model=ShippingAddressResponse)
def update_shipping_address(address_id: int, updated_address: ShippingAddressCreate, db: Session = Depends(get_db)):
    address = db.query(ShippingAddress).filter(ShippingAddress.id == address_id).first()
    if not address:
        raise HTTPException(status_code=404, detail="Shipping address not found")
    for key, value in updated_address.dict().items():
        setattr(address, key, value)
    db.commit()
    db.refresh(address)
    return address

@app.delete("/shipping_addresses/{address_id}")
def delete_shipping_address(address_id: int, db: Session = Depends(get_db)):
    address = db.query(ShippingAddress).filter(ShippingAddress.id == address_id).first()
    if not address:
        raise HTTPException(status_code=404, detail="Shipping address not found")
    db.delete(address)
    db.commit()
    return {"message": f"Shipping address {address_id} deleted successfully"}

# Orders CRUD
@app.post("/orders/", response_model=OrderResponse)
def create_order(order: OrderCreate, db: Session = Depends(get_db)):
    # Get or create user based on email (auto-increment local user_id)
    user = db.query(User).filter(User.email == order.email).first()
    
    if not user:
        # Create new user with auto-incrementing ID
        user = User(
            first_name=order.full_name.split()[0] if order.full_name else "Guest",
            last_name=" ".join(order.full_name.split()[1:]) if len(order.full_name.split()) > 1 else "",
            email=order.email
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    
    # Create order with the user's ID
    new_order = Order(
        user_id=user.id,  # This will be auto-incremented (1, 2, 3, etc.)
        full_name=order.full_name,
        email=order.email,
        shipping_address=order.shipping_address,
        amount_paid=order.amount_paid,
        shipped=order.shipped
    )
    db.add(new_order)
    db.commit()
    db.refresh(new_order)
    return new_order

@app.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(order_id: int, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order

@app.get("/orders/", response_model=List[OrderResponse])
def get_all_orders(db: Session = Depends(get_db)):
    return db.query(Order).all()

@app.put("/orders/{order_id}", response_model=OrderResponse)
def update_order(order_id: int, updated_order: OrderCreate, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    for key, value in updated_order.dict().items():
        setattr(order, key, value)
    db.commit()
    db.refresh(order)
    return order

@app.delete("/orders/{order_id}")
def delete_order(order_id: int, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    db.delete(order)
    db.commit()
    return {"message": f"Order {order_id} deleted successfully"}

# 🛒 Cart Endpoints
@app.post("/cart/add", response_model=CartItemResponse)
def add_to_cart(item: CartItemBase, db: Session = Depends(get_db)):
    # If user_id is provided and not 0, use it; otherwise create/use guest user
    if item.user_id and item.user_id != 0:
        user_id = item.user_id
    else:
        # For guest users, use a special guest user ID or create one
        user_id = None
    
    cart_item = db.query(CartItemDB).filter(
        CartItemDB.product_id == item.product_id,
        CartItemDB.user_id == user_id
    ).first()

    if cart_item:
        cart_item.quantity += item.quantity
    else:
        cart_item = CartItemDB(
            product_id=item.product_id,
            user_id=user_id,
            quantity=item.quantity
        )
        db.add(cart_item)
    
    db.commit()
    db.refresh(cart_item)
    return cart_item

@app.put("/cart/update", response_model=CartItemResponse)
def update_cart(item: CartItemBase, db: Session = Depends(get_db)):
    cart_item = db.query(CartItemDB).filter(
        CartItemDB.product_id == item.product_id,
        CartItemDB.user_id == item.user_id
    ).first()

    if not cart_item:
        raise HTTPException(status_code=404, detail="Cart item not found")

    cart_item.quantity = item.quantity
    db.commit()
    db.refresh(cart_item)
    return cart_item

@app.delete("/cart/delete/{product_id}")
def delete_cart_item(product_id: int, user_id: Optional[int] = None, db: Session = Depends(get_db)):
    cart_item = db.query(CartItemDB).filter(
        CartItemDB.product_id == product_id,
        CartItemDB.user_id == user_id
    ).first()

    if not cart_item:
        raise HTTPException(status_code=404, detail="Cart item not found")

    db.delete(cart_item)
    db.commit()
    return {"message": f"Product {product_id} removed from cart"}

@app.get("/cart/view", response_model=List[CartItemResponse])
def view_cart(user_id: Optional[int] = None, db: Session = Depends(get_db)):
    query = db.query(CartItemDB)
    if user_id is not None:
        query = query.filter(CartItemDB.user_id == user_id)

    cart_items = query.all()

    if not cart_items:
        raise HTTPException(status_code=404, detail="Cart is empty")

    return cart_items

@app.get("/cart/", response_model=List[CartItemResponse])
def get_all_cart(db: Session = Depends(get_db)):
    return db.query(CartItemDB).all()