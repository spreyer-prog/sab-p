def matrix_bmk(values):
    """Only a complete, identical current designation is unambiguous."""
    marks = {(value or '').strip() for value in values}
    if not marks or marks == {''}:
        return '–'
    if len(marks) == 1:
        return next(iter(marks))
    return 'Nicht eindeutig'
