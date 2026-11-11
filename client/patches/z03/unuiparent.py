import sys, hashlib
src, dst = sys.argv[1], sys.argv[2]
d = open(src, 'rb').read()
NEW = b"\telseif C_Manastorm.IsInManastorm() or C_Manastorm.CanEnter(1) then"
OLD = b"\telseif C_Manastorm.CanEnter(1) then"
assert d.count(NEW) == 1
o = d.replace(NEW, OLD, 1)
h = hashlib.sha256(o).hexdigest()
print('sha256', h, 'MATCHES CoA EXPECTED_UI_PARENT' if h == '495ecb3bad858a5af82226eff0f27e2a6276d5f936b3b5ca3c655ea16f51776c' else 'MISMATCH')
open(dst, 'wb').write(o)
