from enum import Enum
from fastapi import FastAPI, HTTPException, status, Query
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import date

app = FastAPI(title="API Quản lý Tiến độ Giao hàng của Đối tác (Logistics)")

class CarrierStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"

class ShiftEnum(str, Enum):
    MORNING = "MORNING"
    AFTERNOON = "AFTERNOON"
    NIGHT = "NIGHT"

class CarrierSchema(BaseModel):
    id: int
    code: str
    name: str
    max_weight_capacity: int
    status: CarrierStatus

class CarrierCreateUpdate(BaseModel):
    code: str = Field(..., min_length=1, description="Mã đối tác không được để trống")
    name: str = Field(..., min_length=3, description="Tên đối tác tối thiểu 3 ký tự")
    max_weight_capacity: int = Field(..., gt=0, description="Tải trọng tối đa phải lớn hơn 0")
    status: CarrierStatus

class ShipmentSchema(BaseModel):
    id: int
    carrier_id: int
    order_reference: str
    total_weight: int
    dispatch_date: str
    shift: ShiftEnum

class ShipmentCreate(BaseModel):
    carrier_id: int
    order_reference: str = Field(..., min_length=1)
    total_weight: int = Field(..., gt=0, description="Khối lượng hàng phải lớn hơn 0")
    dispatch_date: str = Field(..., description="Định dạng YYYY-MM-DD")
    shift: ShiftEnum

carriers = [
    {"id": 1, "code": "GHN", "name": "Giao Hang Nhanh", "max_weight_capacity": 5000, "status": "ACTIVE"},
    {"id": 2, "code": "GHTK", "name": "Giao Hang Tiet Kiem", "max_weight_capacity": 3000, "status": "ACTIVE"},
    {"id": 3, "code": "VTP", "name": "Viettel Post", "max_weight_capacity": 10000, "status": "SUSPENDED"}
]

shipments = [
    {
        "id": 1,
        "carrier_id": 1,
        "order_reference": "ORD-2026-001",
        "total_weight": 4200,
        "dispatch_date": "2026-07-01",
        "shift": "MORNING"
    }
]

@app.post("/carriers", response_model=CarrierSchema, status_code=status.HTTP_201_CREATED)
def create_carrier(carrier_input: CarrierCreateUpdate):
    if any(c["code"].upper() == carrier_input.code.upper() for c in carriers):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mã đối tác '{carrier_input.code}' đã tồn tại trên hệ thống"
        )
        
    new_id = max([c["id"] for c in carriers], default=0) + 1
    new_carrier = {
        "id": new_id,
        "code": carrier_input.code.upper(),
        "name": carrier_input.name,
        "max_weight_capacity": carrier_input.max_weight_capacity,
        "status": carrier_input.status.value
    }
    carriers.append(new_carrier)
    return new_carrier

@app.get("/carriers", response_model=List[CarrierSchema])
def get_all_or_filter_carriers(
    keyword: Optional[str] = Query(None, description="Tìm theo code hoặc name"),
    status: Optional[CarrierStatus] = Query(None, description="Lọc theo trạng thái chuẩn"),
    min_weight: Optional[int] = Query(None, description="Lọc năng lực vận chuyển tối thiểu")
):
    result = carriers
    
    if keyword:
        kw = keyword.lower()
        result = [c for c in result if kw in c["name"].lower() or kw in c["code"].lower()]
        
    if status:
        result = [c for c in result if c["status"] == status.value]
        
    if min_weight is not None:
        result = [c for c in result if c["max_weight_capacity"] >= min_weight]
        
    return result

@app.get("/carriers/{carrier_id}", response_model=CarrierSchema)
def get_carrier_detail(carrier_id: int):
    carrier = next((c for c in carriers if c["id"] == carrier_id), None)
    if not carrier:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Carrier not found")
    return carrier

@app.put("/carriers/{carrier_id}", response_model=CarrierSchema)
def update_carrier(carrier_id: int, carrier_input: CarrierCreateUpdate):
    carrier = next((c for c in carriers if c["id"] == carrier_id), None)
    if not carrier:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Carrier not found")
        
    if any(c["code"].upper() == carrier_input.code.upper() and c["id"] != carrier_id for c in carriers):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã đối tác đã bị trùng với một đối tác khác"
        )
        
    carrier["code"] = carrier_input.code.upper()
    carrier["name"] = carrier_input.name
    carrier["max_weight_capacity"] = carrier_input.max_weight_capacity
    carrier["status"] = carrier_input.status.value
    return carrier

@app.delete("/carriers/{carrier_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_carrier(carrier_id: int):
    global carriers
    for idx, c in enumerate(carriers):
        if c["id"] == carrier_id:
            carriers.pop(idx)
            return None
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Carrier not found")

@app.post("/shipments", response_model=ShipmentSchema, status_code=status.HTTP_201_CREATED)
def create_shipment(shipment_input: ShipmentCreate):
    carrier = next((c for c in carriers if c["id"] == shipment_input.carrier_id), None)
    if not carrier:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail=f"Không tìm thấy đối tác vận chuyển với ID {shipment_input.carrier_id}"
        )
        
    if carrier["status"] != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Không thể gán đơn. Đối tác '{carrier['name']}' đang ở trạng thái {carrier['status']}."
        )
        
    if shipment_input.total_weight > carrier["max_weight_capacity"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Quá tải trọng! Khối lượng hàng ({shipment_input.total_weight}kg) vượt năng lực tối đa của xe ({carrier['max_weight_capacity']}kg)."
        )
        
    is_schedule_conflict = any(
        s["carrier_id"] == shipment_input.carrier_id and
        s["dispatch_date"] == shipment_input.dispatch_date and
        s["shift"] == shipment_input.shift.value
        for s in shipments
    )
    if is_schedule_conflict:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Trùng lịch! Đối tác này đã được xếp xe vào ca {shipment_input.shift.value} ngày {shipment_input.dispatch_date}."
        )
        
    new_shipment_id = max([s["id"] for s in shipments], default=0) + 1
    new_shipment = {
        "id": new_shipment_id,
        "carrier_id": shipment_input.carrier_id,
        "order_reference": shipment_input.order_reference,
        "total_weight": shipment_input.total_weight,
        "dispatch_date": shipment_input.dispatch_date,
        "shift": shipment_input.shift.value
    }
    shipments.append(new_shipment)
    return new_shipment

@app.get("/shipments", response_model=List[ShipmentSchema])
def get_all_shipments():
    return shipments