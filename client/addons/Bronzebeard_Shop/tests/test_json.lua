-- lua5.1 client/addons/Bronzebeard_Shop/tests/test_json.lua  (run from the repository root)
-- Decodes the exact payload shapes the core sends (src/server/coa/BronzebeardShop.cpp) and round-trips requests.
dofile("client/addons/Bronzebeard_Shop/Json.lua")
local J = BBShopJSON
local failures = 0
local function check(name, cond)
	if not cond then
		failures = failures + 1
		print("FAIL " .. name)
	end
end

local cfg = J.decode('{"v":1,"enabled":true,"test":false,"webUrl":"https://example.lan","currencies":["DP","VP"],"catalogVersion":3,"gifts":true}')
check("config enabled", cfg and cfg.enabled == true and cfg.test == false)
check("config version", cfg and cfg.catalogVersion == 3 and cfg.currencies[2] == "VP")
local bal = J.decode('{"dp":75,"vp":0,"locked":false,"pending":1,"test":true}')
check("balance", bal and bal.dp == 75 and bal.pending == 1 and bal.test == true)
local cat = J.decode('{"v":2,"cats":[[4,0,"mounts","Mounts","Interface\\\\AddOns\\\\x"]],"offers":[["v-1777373","vanity",1777373,4,25,null,15,null,null],["svc-race","service",0,13,15,null,2,12,1767225600]]}')
check("catalog cats", cat and cat.cats[1][3] == "mounts" and cat.cats[1][5] == "Interface\\AddOns\\x")
check("catalog offer", cat and cat.offers[1][1] == "v-1777373" and cat.offers[1][5] == 25 and cat.offers[1][6] == nil)
check("catalog sale", cat and cat.offers[2][8] == 12 and cat.offers[2][9] == 1767225600)
local err = J.decode('{"code":"insufficient_funds","message":"You do not have enough Donation Points."}')
check("error", err and err.code == "insufficient_funds")
local notice = J.decode('{"id":7,"kind":"gift","sku":"i-777800","item":777800,"orderId":"01M78W1XPVHTAY928JAQE4A35N","from":"Thorgrim"}')
check("notice", notice and notice.kind == "gift" and notice.from == "Thorgrim" and notice.item == 777800)
check("malformed", J.decode('{"sku":') == nil and J.decode("") == nil)
local req = J.decode(J.encode({ sku = "v-1", idem = "17000000000042", on = true }))
check("roundtrip", req and req.sku == "v-1" and req.idem == "17000000000042" and req.on == true)
check("escape", J.decode(J.encode({ m = 'a"b\\c' })).m == 'a"b\\c')
check("empty array", J.encode({}) == "{}")

if failures == 0 then
	print("JSON TESTS: PASSED")
else
	print("JSON TESTS: FAILED (" .. failures .. ")")
	os.exit(1)
end
