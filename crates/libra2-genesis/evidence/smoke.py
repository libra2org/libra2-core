from runtime import *

c = Cell("smoke", sys.argv[1])
try:
    c.setup("live")
    assert c.b["cash"] == [240, 30, 15, 15]
    c.tx("tick")
    c.finish()
finally:
    c.close()
