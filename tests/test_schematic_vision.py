import base64
import io

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.main import app


def test_image_region_inspection_keeps_crossings_and_junction_suggestions_distinct():
    image = Image.new('L',(180,90),'white')
    draw = ImageDraw.Draw(image)
    for center in (45,135):
        draw.line((center-29,45,center+29,45),fill='black',width=3)
        draw.line((center,16,center,74),fill='black',width=3)
    draw.ellipse((129,39,141,51),fill='black')
    data = io.BytesIO()
    image.save(data,format='PNG')
    payload = {'image_base64':base64.b64encode(data.getvalue()).decode(), 'crops':[
        {'x':0,'y':0,'width':90,'height':90}, {'x':90,'y':0,'width':90,'height':90}
    ]}
    client = TestClient(app)
    response = client.post('/v2/vision/symbols',json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert [region['label'] for region in result['regions']] == ['crossing','junction']
    assert 'design' not in result
    assert 'do not establish' in result['note']
    payload['crops'][1]['x'] += 1
    assert client.post('/v2/vision/symbols',json=payload).status_code == 422


def test_image_region_inspection_rejects_malformed_payload():
    response = TestClient(app).post('/v2/vision/symbols',json={
        'image_base64':'!!!!', 'crops':[{'x':0,'y':0,'width':32,'height':32}]
    })
    assert response.status_code == 422
    assert 'valid still' in response.json()['detail']
