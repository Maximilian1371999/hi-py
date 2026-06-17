# app/utils/encoding.py
def fix_encoding(code):
    try:
        code.encode('utf-8').decode('utf-8')
        return code
    except UnicodeDecodeError:
        for enc in ['cp1251', 'cp866', 'iso-8859-1', 'koi8-r']:
            try:
                return code.encode('latin1').decode(enc)
            except:
                continue
        return code.encode('ascii', 'ignore').decode('ascii')