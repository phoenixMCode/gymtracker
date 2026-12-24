def split_preset(settings, email):
    configured = (
        settings.onboarding_split_email,
        settings.onboarding_split_name,
        settings.onboarding_split_days,
        settings.onboarding_split_rest_after,
    )
    if not any(configured):
        return None
    if not all(configured[:3]):
        raise ValueError('An onboarding split preset needs an email, split name and workout days')
    raw_days = settings.onboarding_split_days.replace('\r\n', '\n').replace('\n', '|')
    days = [item.strip() for item in raw_days.split('|') if item.strip()]
    try:
        rest_after = [int(item.strip()) for item in settings.onboarding_split_rest_after.split(',') if item.strip()]
    except ValueError:
        raise ValueError('ONBOARDING_SPLIT_REST_AFTER must be comma-separated workout day numbers') from None
    if (
        not 1 <= len(days) <= 28
        or len(days) + len(rest_after) > 28
        or len(settings.onboarding_split_name) > 120
        or any(len(day) > 120 for day in days)
        or len(rest_after) != len(set(rest_after))
        or any(position < 1 or position > len(days) for position in rest_after)
    ):
        raise ValueError('The configured onboarding split preset is invalid')
    if not email or email.casefold() != settings.onboarding_split_email.casefold():
        return None
    return {
        'name': settings.onboarding_split_name,
        'days': '\n'.join(days),
        'rest_after': ','.join(str(position) for position in rest_after),
        'diagram_model': 'female',
        'focus': 'Glute-focused training. Prioritize hip thrusts, leg press and Romanian deadlifts; assign the exercises in Program after setup.',
    }
