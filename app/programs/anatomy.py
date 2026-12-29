MUSCLE_GROUPS = {
    'Quadriceps': ['Rectus femoris', 'Vastus lateralis', 'Vastus medialis', 'Vastus intermedius'],
    'Hamstrings': ['Biceps femoris (long head)', 'Biceps femoris (short head)', 'Semitendinosus', 'Semimembranosus'],
    'Glutes': ['Gluteus maximus', 'Gluteus medius', 'Gluteus minimus'],
    'Adductors': ['Adductor magnus', 'Adductor longus', 'Adductor brevis'],
    'Calves': ['Gastrocnemius', 'Soleus'],
    'Chest': ['Pectoralis major (sternal fibers)', 'Pectoralis major (clavicular fibers)'],
    'Lats': ['Latissimus dorsi', 'Teres major'],
    'Trapezius': ['Upper trapezius', 'Middle trapezius', 'Lower trapezius'],
    'Rhomboids': ['Rhomboid major', 'Rhomboid minor'],
    'Spinal erectors': ['Erector spinae'],
    'Front delts': ['Anterior deltoid'],
    'Side delts': ['Lateral deltoid'],
    'Rear delts': ['Posterior deltoid'],
    'Biceps': ['Biceps brachii (long head)', 'Biceps brachii (short head)'],
    'Brachialis': ['Brachialis'],
    'Forearms': ['Brachioradialis', 'Wrist flexors', 'Wrist extensors'],
    'Triceps': ['Triceps brachii (long head)', 'Triceps brachii (lateral head)', 'Triceps brachii (medial head)'],
    'Abdominals': ['Rectus abdominis', 'Transversus abdominis'],
    'Obliques': ['Internal oblique', 'External oblique'],
    'Rotator cuff': ['Supraspinatus', 'Infraspinatus', 'Teres minor', 'Subscapularis'],
    'Serratus anterior': ['Serratus anterior'],
}
MUSCLE_TO_GROUP = {muscle.casefold(): group for group,muscles in MUSCLE_GROUPS.items() for muscle in muscles}

_NAMES = {n.casefold(): n for n in MUSCLE_GROUPS}
_NAMES.update({n.casefold(): n for names in MUSCLE_GROUPS.values() for n in names})
for name in list(_NAMES.values()):
    if name.endswith('s') and not name.endswith(('is', 'us', 'ves')):
        _NAMES.setdefault(name[:-1].casefold(), name)
    elif name.endswith(('deltoid', 'oblique')):
        _NAMES[name.casefold() + 's'] = name
_NAMES.update({
    'ab': 'Abdominals', 'abdominal': 'Abdominals', 'quad': 'Quadriceps', 'quads': 'Quadriceps', 'calf': 'Calves',
    'trap': 'Trapezius', 'traps': 'Trapezius', 'lower back': 'Spinal erectors',
    'pec': 'Chest', 'pecs': 'Chest', 'abs': 'Abdominals', 'mid chest': 'Pectoralis major (sternal fibers)',
    'upper chest': 'Pectoralis major (clavicular fibers)',
    'biceps brachii': 'Biceps', 'triceps brachii': 'Triceps',
})
for region in ('front', 'side', 'rear'):
    for suffix in ('deltoid', 'deltoids'):
        _NAMES[f'{region} {suffix}'] = f'{region.title()} delts'
for arm in ('Biceps', 'Triceps'):
    for muscle in MUSCLE_GROUPS[arm]:
        head = muscle.split('(')[1].rstrip(')')
        for prefix in (arm.lower(), arm.lower()[:-1]):
            _NAMES[f'{prefix} {head}'] = muscle


def normalized(names, *, strict=False):
    """Keep unfamiliar source labels readable, but reject new arbitrary form values."""
    result = {}
    for name in names:
        label = ' '.join(name.split())
        if not label:
            continue
        canonical = _NAMES.get(label.casefold())
        if strict and not canonical:
            raise ValueError('Choose muscles from the muscle list')
        value = canonical or name.strip()
        result.setdefault(value.casefold(), value)
    return list(result.values())


def groups_for(muscles):
    return sorted({MUSCLE_TO_GROUP.get(m.casefold(), m) for m in normalized(muscles)
                   if m in MUSCLE_GROUPS or m.casefold() in MUSCLE_TO_GROUP})
