"""V2 prompt-to-netlist and editable-render endpoints."""
import base64
import binascii
import gzip
import json
import os
import re
import secrets
from pathlib import Path
from typing import Literal
from xml.etree import ElementTree as ET
from PIL import Image, UnidentifiedImageError
import resvg_py
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import HTMLResponse, Response
from pydantic import Field
from starlette.concurrency import run_in_threadpool
from app.calculations import calculate
from app.catalog import CATALOG, HARDWARE_DATA
from app.circuitlm import draft_local
from app.design import MAX_COMPONENTS, Design, Strict, check_design
from app.design_examples import EXAMPLES, led_bank
from app.edif_export import export_edif
from app.schematic_vision import decode_crops, inspect_symbol
from app.route_repair import render_repaired, route_names
from app.wiring_audit import verify_wiring
from app.wiring_render import connection_table, render_wiring
from app.symbol_library import LICENSE, SOURCE, normalized, registry, specification

router=APIRouter()
LED_BANK_PROMPT = re.compile(r'(?:(?:create|draw|make|generate) (?:an? )?)?(\d{1,3})[- ](?:channel )?led bank')

def authenticate(x_api_key: str | None=Header(default=None)):
    key=os.getenv('CIRCUIT_API_KEY')
    if key and not secrets.compare_digest(x_api_key or '',key): raise HTTPException(401,'Invalid API key')

class RenderRequest(Strict):
    illustrations: bool=True
    design: Design
    image_format: Literal['svg','png']='svg'

class DraftRequest(Strict):
    prompt: str=Field(min_length=3,max_length=12000)
    parser: Literal['auto','builtin','local']='auto'
    previous_design: Design | None=None

class Crop(Strict):
    x: int=Field(ge=0)
    y: int=Field(ge=0)
    width: int=Field(ge=8,le=1024)
    height: int=Field(ge=8,le=1024)


class SymbolInspection(Strict):
    image_base64: str=Field(min_length=1,max_length=2_000_000)
    crops: list[Crop]=Field(min_length=1,max_length=12)


class ModelProposal(Strict):
    design: Design | None
    unresolved: list[str]=Field(max_length=50)
    explanation: str=Field(max_length=2000)


def builtin_design(prompt):
    clean=prompt.strip().lower().rstrip('.')
    if clean in {'arduino uno with a 16x2 lcd','arduino uno + 16x2 lcd','controller_lcd','create an arduino uno with a 16x2 lcd'}:
        return EXAMPLES['controller_lcd']()
    if clean=='two-stage rc filter': return EXAMPLES['rc_ladder']()
    if clean in EXAMPLES: return EXAMPLES[clean]()
    if clean in {'5v led with 330 ohm resistor','three component led circuit'}: return led_bank(1)
    match=LED_BANK_PROMPT.fullmatch(clean)
    if match:
        count=int(match[1])
        max_channels=(MAX_COMPONENTS-1)//2
        if not 1<=count<=max_channels:
            raise ValueError(f'LED bank supports 1–{max_channels} channels')
        return led_bank(count)
    # Explicit connection language accommodates arbitrary combinations without
    # silently inventing pin assignments or ignoring unrecognized prose.
    components=[];nets=[];title='Custom circuit draft'
    for number,line in enumerate(prompt.splitlines(),1):
        line=line.strip()
        if not line or line.startswith('#'): continue
        fields=line.split(maxsplit=3)
        if fields[0].lower()=='component' and len(fields)>=3:
            components.append(dict(ref=fields[1],part=fields[2],value=fields[3] if len(fields)==4 else ''))
        elif fields[0].lower()=='net' and len(fields)>=3:
            tail=line.split(maxsplit=2)[2]
            nets.append(dict(name=fields[1],pins=re.split(r'[,\s]+',tail.strip())))
        elif line.lower().startswith('title '): title=line[6:]
        else: raise ValueError(f'Line {number} needs clarification. Built-in mode accepts the exact example prompts or component/net lines. Select AI mode for free-form requests; no unrecognized components have been dropped.')
    return Design(title=title,components=components,nets=nets)

async def ai_design(req):
    return draft_local(req.prompt, req.previous_design)


def automatic_design(prompt):
    if re.match(r'\s*(?:#|component\s|net\s|title\s)', prompt, re.I) or LED_BANK_PROMPT.fullmatch(prompt.strip().lower().rstrip('.')):
        return builtin_design(prompt)
    try:
        return builtin_design(prompt)
    except ValueError:
        return draft_local(prompt)

def result_for(design,image_format='svg',illustrations=True):
    validation=check_design(design)
    if design.presentation=='wiring':
        svg,boxes,size=render_wiring(design)
        routing_audit=verify_wiring(svg,{net.name:net.pins for net in design.nets})
        if not routing_audit['passed']:
            raise HTTPException(422,'The schematic could not be routed and verified. Review the affected nets: '
                                + ', '.join(routing_audit['wiring_failures']))
    else:
        svg,boxes,size,routing_audit=render_repaired(design,validation)
    expected_pins = {pin:net.name for net in design.nets for pin in net.pins}
    rendered_pins = [(node.get('data-pin'),node.get('data-net')) for node in ET.fromstring(svg).iter()
                     if node.get('data-pin')]
    if len(rendered_pins)!=len(expected_pins) or dict(rendered_pins)!=expected_pins or not routing_audit['passed']:
        raise HTTPException(422,'The rendered schematic did not pass pin and connection checks.')
    # Persist positions to make drag/edit/import round trips deterministic.
    data=design.model_dump(exclude_none=True)
    if design.presentation!='wiring':
        for c in data['components']:
            x,y,_,_=boxes[c['ref']];c['position']={'x':x,'y':y}
    if not illustrations and 'data-hardware-art' in svg:
        root=ET.fromstring(svg)
        for parent in list(root.iter()):
            for child in list(parent):
                if child.get('data-hardware-art') is not None:
                    parent.remove(child)
        ET.register_namespace('', 'http://www.w3.org/2000/svg')
        svg=ET.tostring(root,encoding='unicode')
    image={'mime_type':'image/svg+xml','svg':svg}
    if image_format=='png':
        zoom=min(2,4096/max(size))
        png=resvg_py.svg_to_bytes(svg_string=svg,zoom=zoom,font_files=[str(Path(__file__).with_name('fonts')/'SchematicSans.ttf')])
        image={'mime_type':'image/png','base64':base64.b64encode(png).decode()}
    symbol_parts = {c.part:specification(c.part) for c in design.components if c.part in registry()}
    return dict(schema_version='2.0',design=data,validation=validation,image=image,symbol_parts=symbol_parts,
                routing='Continuous wire routes where feasible; matching labels connect unrouted nets. Interior wire crossings connect only at junction dots.',
                routing_audit=routing_audit, connection_table=connection_table(design),
                calculations=calculate(design,validation),
                routed_nets=routing_audit['continuous_nets'] if design.presentation=='wiring' else sorted(route_names(svg)),
                unrouted_nets=routing_audit['terminal_connected_nets'] if design.presentation=='wiring' else sorted(set(n.name for n in design.nets)-route_names(svg)),
                bill_of_materials=[dict(ref=c.ref,part=c.part,value=c.value) for c in design.components])

@router.post('/v2/export/edif',dependencies=[Depends(authenticate)],response_class=Response,
             responses={200:{'content':{'application/x-edif':{'schema':{'type':'string','format':'binary'}}}}},
             summary='Export verified grouped wiring as experimental EDIF 2.0.0')
def edif(design: Design):
    if design.presentation!='wiring':
        raise HTTPException(422,'Experimental EDIF export currently requires a grouped wiring design.')
    if check_design(design)['errors']:
        raise HTTPException(422,'Resolve electrical validation errors before exporting.')
    svg,boxes,size=render_wiring(design)
    if not verify_wiring(svg,{net.name:net.pins for net in design.nets})['passed']:
        raise HTTPException(422,'The schematic geometry did not pass routing verification.')
    return Response(export_edif(design,svg,boxes,size),media_type='application/x-edif',
                    headers={'Content-Disposition':'attachment; filename="circuit-ai.edf"'})


@router.get('/studio',response_class=HTMLResponse)
def studio(): return Path(__file__).with_name('studio.html').read_text()

@router.get('/v2/catalog')
def catalog():
    return dict(version='0.5.4',parts=CATALOG,symbol_count=len(registry()),limits=dict(components=MAX_COMPONENTS,nets=1000,custom_parts=100,pins_per_custom_part=64),
                ai_configured=True,
                notes='Definitions with pin_labels use the cited package pin numbers. Generic symbols use logical terminal names.')

@router.get('/v2/hardware-source/sparkfun_bme280_sen13676', response_class=Response,
            summary='Download the published SparkFun SEN-13676 EAGLE schematic')
def sparkfun_bme280_source():
    filename='SparkFun_BME280_Breakout.sch'
    content=gzip.decompress((HARDWARE_DATA/(filename+'.gz')).read_bytes())
    return Response(content,media_type='application/octet-stream',
                    headers={'Content-Disposition':f'attachment; filename="{filename}"'})


@router.get('/v2/symbols')
def symbols(q: str = '', limit: int = 25):
    if not 1 <= limit <= 100 or len(q)>100:
        raise HTTPException(422,'Use a search up to 100 characters and a limit between 1 and 100.')
    query = normalized(q)
    entries = registry()
    matches = [part for part, entry in entries.items()
               if query in normalized(entry[0]) or query == part]
    matches.sort(key=lambda part: (normalized(entries[part][0].split(':',1)[1])!=query,
                                   normalized(entries[part][0])))
    return dict(total=len(entries), matches=len(matches), source=SOURCE, license=LICENSE,
                parts={part:specification(part) for part in matches[:limit]})


@router.get('/v2/examples')
def examples(): return {k:f().model_dump(exclude_none=True) for k,f in EXAMPLES.items()}

@router.post('/v2/vision/symbols', dependencies=[Depends(authenticate)],
             summary='Suggest symbol classes for selected image regions')
def vision_symbols(req: SymbolInspection):
    try:
        data=base64.b64decode(req.image_base64,validate=True)
        boxes=[(crop.x,crop.y,crop.width,crop.height) for crop in req.crops]
        results=[inspect_symbol(image) for image in decode_crops(data,boxes)]
    except (binascii.Error, UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise HTTPException(422,'Supply a valid still PNG, JPEG or WebP image.') from exc
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    return dict(model='circuitlm-symbol-crops-v1',regions=results,
                note='Review each suggestion. Symbol crops do not establish pin numbers, values or net connections.')


@router.post('/v2/render',dependencies=[Depends(authenticate)])
async def render(req:RenderRequest): return await run_in_threadpool(result_for,req.design,req.image_format,req.illustrations)

@router.post('/v2/validate',dependencies=[Depends(authenticate)])
def validate(design:Design): return check_design(design)

@router.post('/v2/draft',dependencies=[Depends(authenticate)])
async def draft(req:DraftRequest):
    if req.parser=='builtin' and req.previous_design:
        raise HTTPException(422,'Use AI mode to revise an existing design with prose, or edit the component/net tables directly.')
    try:
        if req.parser=='local' or req.previous_design is not None:
            design=await ai_design(req)
        elif req.parser=='auto':
            design=automatic_design(req.prompt)
        else:
            design=builtin_design(req.prompt)
    except ValueError as exc: raise HTTPException(422,str(exc))
    result=await run_in_threadpool(result_for,design)
    result['parser']=req.parser
    result['validation']['prompt_interpretation_requires_review']=True
    return result
