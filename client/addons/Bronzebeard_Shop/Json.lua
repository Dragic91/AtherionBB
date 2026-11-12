-- Bronzebeard Shop: the small JSON subset the BBSHOP channel uses (objects, arrays, strings, numbers, true/false/null).
-- docs/systems/P20-shop-spec.md 10.3. Lua 5.1, no globals besides BBShopJSON.
BBShopJSON = {}

local escapes = { ['"'] = '\\"', ["\\"] = "\\\\", ["\n"] = "\\n", ["\t"] = "\\t", ["\r"] = "" }

local function encodeString(s)
	return '"' .. tostring(s):gsub('[%c"\\]', function(c) return escapes[c] or "" end) .. '"'
end

local function isArray(t)
	local n = 0
	for k in pairs(t) do
		if type(k) ~= "number" then
			return false
		end
		n = n + 1
	end
	return n == #t
end

function BBShopJSON.encode(value)
	local kind = type(value)
	if kind == "nil" then
		return "null"
	elseif kind == "boolean" then
		return value and "true" or "false"
	elseif kind == "number" then
		return string.format("%d", value) == tostring(value) and string.format("%d", value) or tostring(value)
	elseif kind == "string" then
		return encodeString(value)
	elseif kind == "table" then
		local out = {}
		if isArray(value) and next(value) ~= nil then
			for i = 1, #value do
				out[i] = BBShopJSON.encode(value[i])
			end
			return "[" .. table.concat(out, ",") .. "]"
		end
		for k, v in pairs(value) do
			out[#out + 1] = encodeString(k) .. ":" .. BBShopJSON.encode(v)
		end
		return "{" .. table.concat(out, ",") .. "}"
	end
	return "null"
end

local decodeValue

local function skip(s, i)
	return s:find("[^ \t\r\n]", i) or (#s + 1)
end

local function decodeString(s, i)
	local out, j = {}, i + 1
	while j <= #s do
		local c = s:sub(j, j)
		if c == '"' then
			return table.concat(out), j + 1
		elseif c == "\\" then
			local n = s:sub(j + 1, j + 1)
			local map = { n = "\n", t = "\t", r = "", ['"'] = '"', ["\\"] = "\\", ["/"] = "/" }
			if n == "u" then
				local code = tonumber(s:sub(j + 2, j + 5), 16) or 63
				out[#out + 1] = code < 128 and string.char(code) or "?"
				j = j + 6
			else
				out[#out + 1] = map[n] or n
				j = j + 2
			end
		else
			out[#out + 1] = c
			j = j + 1
		end
	end
	error("unterminated string")
end

function decodeValue(s, i)
	i = skip(s, i)
	local c = s:sub(i, i)
	if c == "{" then
		local obj = {}
		i = skip(s, i + 1)
		if s:sub(i, i) == "}" then
			return obj, i + 1
		end
		while true do
			local key
			key, i = decodeString(s, skip(s, i))
			i = skip(s, i)
			if s:sub(i, i) ~= ":" then error("expected :") end
			obj[key], i = decodeValue(s, i + 1)
			i = skip(s, i)
			local sep = s:sub(i, i)
			if sep == "}" then return obj, i + 1 end
			if sep ~= "," then error("expected , or }") end
			i = i + 1
		end
	elseif c == "[" then
		local arr, n = {}, 0
		i = skip(s, i + 1)
		if s:sub(i, i) == "]" then
			return arr, i + 1
		end
		while true do
			local v
			v, i = decodeValue(s, i)
			n = n + 1
			arr[n] = v
			i = skip(s, i)
			local sep = s:sub(i, i)
			if sep == "]" then return arr, i + 1 end
			if sep ~= "," then error("expected , or ]") end
			i = i + 1
		end
	elseif c == '"' then
		return decodeString(s, i)
	elseif s:sub(i, i + 3) == "true" then
		return true, i + 4
	elseif s:sub(i, i + 4) == "false" then
		return false, i + 5
	elseif s:sub(i, i + 3) == "null" then
		return nil, i + 4
	end
	local num = s:match("^-?%d+%.?%d*[eE]?[-+]?%d*", i)
	if num and num ~= "" then
		return tonumber(num), i + #num
	end
	error("unexpected character at " .. i)
end

function BBShopJSON.decode(s)
	if type(s) ~= "string" or s == "" then
		return nil
	end
	local ok, value = pcall(decodeValue, s, 1)
	if ok then
		return value
	end
	return nil
end
