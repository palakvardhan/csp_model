import ast
for fn in ['app.py', 'data_loader.py']:
    try:
        ast.parse(open(fn).read())
        print(fn + ': syntax OK')
    except SyntaxError as e:
        print(fn + ': SYNTAX ERROR line ' + str(e.lineno) + ' - ' + str(e.msg))
