"""Optional offline, range-specific annotations for local B-roll proofs."""
from contextlib import closing
import hashlib
import io
import json
import sqlite3
import re

from qwen_model import REVISION

# Retain only bounded visual cues from the caption. Never store or run model text.
PATTERNS = {
    'smiling': r'smiles?|smiling|grins?|grinning',
    'laughing': r'laughs?|laughing|giggling',
    'crying': r'crying|weeping',
    'frowning': r'frowns?|frowning',
    'raised_eyebrows': r'raised eyebrows|rais(?:es?|ing) (?:his |her |their )?eyebrows',
    'open_mouth': r'open mouth|mouth open',
    'turning_head': r'turn(?:s|ing)? (?:his |her |their )?(?:head|around)|look(?:s|ing)? back',
    'looking_at_camera': r'look(?:s|ing)? (?:directly )?(?:at|towards?|into) (?:the )?camera',
    'looking_away': r'look(?:s|ing)? away',
    'making_eye_contact': r'look(?:s|ing)? at each other|eye contact',
    'waving': r'waving|waves? (?:at|to|his|her|their)',
    'pointing': r'pointing|points (?:at|to)',
    'clapping': r'clapping|claps',
    'hugging': r'embracing|hugging|hugs',
    'holding_hands': r'hold(?:s|ing)? hands',
    'high_five': r'high[- ]fiv(?:e|ing)',
    'dancing': r'dancing|dances',
    'walking': r'walk(?:s|ing)?|strolling',
    'running': r'running|jogging',
    'taking_photo': r'tak(?:es?|ing) (?:a )?(?:photo|selfie|picture)s?',
    'feeding': r'feeding',
    'eating': r'eat(?:s|ing)?|chewing|taking a bite',
    'drinking': r'drink(?:s|ing) from|sipping|drinking',
    'pouring': r'pouring|pours',
    'cooking': r'cooking|being cooked|grilling|frying|preparing food',
    'serving': r'serving|served|serves',
    'passing_object': r'handing|passing (?:a|the)',
    'lifting_food': r'(?:pick(?:s|ing)? up|lift(?:s|ing)?) .{0,24}(?:noodles|food|rice|chopsticks)',
    'raising_glass': r'(?:rais(?:ing|es)|lift(?:s|ing)) (?:a|their|his|her) (?:glass|cup)',
    'talking': r'talking|speaking|chatting|conversing',
    'leaning_in': r'lean(?:s|ing)? (?:in|forward)',
    'nodding': r'nodding|nods',
    'shaking_head': r'shak(?:es|ing) (?:his|her|their) head',
}
LABELS = set(PATTERNS)
SYNONYMS = {
    'smiling':'smile smiles grinning grin',
    'laughing':'laugh laughs laughter giggling',
    'crying':'tears weeping', 'frowning':'frown',
    'turning_head':'turning turns', 'waving':'wave waves',
    'hugging':'hug hugs embracing', 'walking':'walk walks',
    'drinking':'sipping', 'talking':'speaking chatting',
    'taking_photo':'photographing', 'lifting_food':'lifting_chopsticks',
}
PROMPT = ("Describe the main action in this sequence of six frames from left to right. "
          "If a facial expression is clearly visible name it, otherwise omit it. "
          "Only describe what is visible. One short sentence.")
VERSION = hashlib.sha256((REVISION+PROMPT+'grid1').encode()).hexdigest()[:20]


def grid(pictures):
    from PIL import Image, ImageOps
    size = (320,192) if pictures[0].width >= pictures[0].height else (192,320)
    out = Image.new('RGB',(3*size[0],2*size[1]))
    for i,pic in enumerate(pictures):
        out.paste(ImageOps.pad(pic,size),((i%3)*size[0],(i//3)*size[1]))
    buf = io.BytesIO()
    out.save(buf,'PNG')
    return buf.getvalue()


def decode(raw):
    if not isinstance(raw,str) or not 8 <= len(raw) <= 400 or any(c in raw for c in '[]{}'):
        raise ValueError('Invalid observation')
    text = raw.lower()
    if re.search(r"\b(statue|sculpture|painting|poster|mannequin|no|not|without|unclear|possibly|maybe)\b",text):
        return []
    return [label for label,pattern in PATTERNS.items()
            if re.search(r'\b(?:'+pattern+r')\b',text)]


def cached(con):
    con.execute('''CREATE TABLE IF NOT EXISTS actions(
        id TEXT, start INTEGER, end INTEGER, version TEXT, labels TEXT,
        PRIMARY KEY(id,start,end))''')
    return {(uid,start,end): json.loads(labels) for uid,start,end,labels in
            con.execute('SELECT id,start,end,labels FROM actions WHERE version=?',(VERSION,))}


def annotate(db, rows, images, infer):
    report = dict(reused=0, analyzed=0, held=0)
    with closing(sqlite3.connect(db)) as con, con:
        known = cached(con)
        pending = []
        for row,image in zip(rows,images,strict=True):
            key = row['id'],row['in'],row['out']
            if key in known:
                row['ai_labels'] = known[key]
                report['reused'] += 1
            else:
                pending.append((key,row,image))
        if pending:
            replies,_ = infer([p[2] for p in pending],PROMPT)
            for (key,row,_),raw in zip(pending,replies,strict=True):
                try:
                    labels = decode(raw)
                except ValueError:
                    report['held'] += 1
                    continue
                con.execute('REPLACE INTO actions VALUES(?,?,?,?,?)',
                            (*key,VERSION,json.dumps(labels)))
                row['ai_labels'] = labels
                report['analyzed'] += 1
    return report


def dismiss(db, uid, start, end, label):
    """Remove one unsupported observation without voting on the footage."""
    with closing(sqlite3.connect(db)) as con, con:
        con.execute('BEGIN IMMEDIATE')
        labels = cached(con).get((uid,start,end),[])
        if label not in labels:
            raise ValueError('No such cue for this exact range')
        labels.remove(label)
        con.execute('UPDATE actions SET labels=? WHERE id=? AND start=? AND end=? AND version=?',
                    (json.dumps(labels),uid,start,end,VERSION))
