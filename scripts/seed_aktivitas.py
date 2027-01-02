"""Isi data contoh aktivitas. Jalankan dari folder backend: python -m scripts.seed_aktivitas"""
from sqlmodel import Session, select

from app.db.models import Device, InspectionSession, InspectionType, SessionStatus, User
from app.db.session import engine

CONTOH = [
    ("camera", "Sony", "A6400", "Lensa bersih, shutter count belum dicek.", InspectionType.buyer_pre_cod, SessionStatus.in_progress),
    ("phone", "iPhone", "11", "Baterai 84%, layar mulus, fungsi normal.", InspectionType.buyer_live_cod, SessionStatus.completed),
    ("camera", "Canon", "600D", "Flash rusak dan body berjamur, kelengkapan box lengkap.", InspectionType.seller, SessionStatus.in_progress),
]

with Session(engine) as s:
    for user in s.exec(select(User)).all():
        if s.exec(select(InspectionSession).where(InspectionSession.user_id == user.id)).first():
            print("dilewati (sudah ada data):", user.email)
            continue
        for category, brand, model, catatan, kind, status in CONTOH:
            device = Device(created_by=user.id, category=category, brand=brand, model=model, specs={"catatan": catatan})
            s.add(device)
            s.commit()
            s.add(InspectionSession(device_id=device.id, user_id=user.id, inspection_type=kind, status=status))
            s.commit()
        print("diisi:", user.email)
