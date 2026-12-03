
import unicodedata

def canonical(value):
    text=unicodedata.normalize('NFKC',str(value))
    for char in '“”‘’\"\'':text=text.replace(char,'')
    for char in '－—–−':text=text.replace(char,'-')
    return ''.join(text.split())
