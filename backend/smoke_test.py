"""Smoke test — run with DATABASE_URL=sqlite:///:memory: python smoke_test.py"""
import os
os.environ.setdefault('DATABASE_URL', 'sqlite:///:memory:')
os.environ.setdefault('DEFAULT_OWNER_EMAIL', 'owner@example.com')

from fastapi.testclient import TestClient
from app.db.session import Base, engine
import app.models  # noqa: F401
from app.main import app
from app.db.seed import seed


def main():
    Base.metadata.create_all(engine)
    seed()
    c = TestClient(app)

    # Auth
    r = c.post('/api/v1/auth/login', json={'email': 'owner@example.com', 'password': 'changeme123'})
    assert r.status_code == 200, r.text
    token = r.json()['access_token']
    h = {'Authorization': f'Bearer {token}'}
    print('✓ auth/login + JWT')

    r = c.get('/api/v1/auth/me', headers=h)
    assert r.json()['role'] == 'owner'
    print('✓ auth/me with role claim')

    # Animal
    r = c.post('/api/v1/animals', json={
        'tag_number': 'A001', 'sex': 'female', 'breed': 'Holstein', 'status': 'lactating'
    }, headers=h)
    assert r.status_code == 201, r.text
    animal_id = r.json()['id']
    print(f'✓ animal created (id={animal_id})')

    # Milking + summary
    r = c.post('/api/v1/milkings', json={
        'animal_id': animal_id, 'milking_date': '2026-05-17', 'shift': 'morning', 'volume_liters': 25.5
    }, headers=h)
    assert r.status_code == 201
    r = c.get('/api/v1/milkings/summary/daily?days=7', headers=h)
    assert len(r.json()) == 7
    print('✓ milking + 7-day summary')

    # Inventory with stock calc
    r = c.post('/api/v1/inventory/items', json={
        'name': 'Hay', 'category': 'feed', 'unit': 'kg', 'reorder_threshold': 100
    }, headers=h)
    item_id = r.json()['id']
    c.post('/api/v1/inventory/movements', json={
        'item_id': item_id, 'direction': 'in', 'quantity': 500, 'movement_date': '2026-05-17'
    }, headers=h)
    c.post('/api/v1/inventory/movements', json={
        'item_id': item_id, 'direction': 'out', 'quantity': 150, 'movement_date': '2026-05-17'
    }, headers=h)
    r = c.get('/api/v1/inventory/items', headers=h)
    assert r.json()[0]['current_stock'] == 350.0, r.json()
    print('✓ inventory IN/OUT → stock = 350')

    # Birth auto-creates calf
    r = c.post('/api/v1/births', json={
        'dam_id': animal_id, 'birth_date': '2026-05-17',
        'calf_tag_number': 'C001', 'calf_sex': 'female'
    }, headers=h)
    assert r.status_code == 201, r.text
    r = c.get('/api/v1/animals', headers=h)
    assert len(r.json()) == 2
    print('✓ birth auto-creates calf animal')

    # Sale marks animal SOLD
    r = c.post('/api/v1/transactions', json={
        'animal_id': animal_id, 'direction': 'sale', 'transaction_date': '2026-05-17',
        'counterparty': 'Buyer Co', 'price': 1500
    }, headers=h)
    assert r.status_code == 201
    r = c.get(f'/api/v1/animals/{animal_id}', headers=h)
    assert r.json()['status'] == 'sold'
    print('✓ sale → animal status=sold')

    # Death cannot be recorded on already-sold animal
    r = c.post('/api/v1/deaths', json={
        'animal_id': animal_id, 'death_date': '2026-05-17'
    }, headers=h)
    assert r.status_code == 409
    print('✓ death blocked on sold animal (409)')

    # Counts
    r = c.get('/api/v1/animals/count', headers=h)
    print(f'✓ counts: {r.json()}')

    print()
    print('ALL TESTS PASSED ✓')


if __name__ == '__main__':
    main()
