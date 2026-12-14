-- Forge Mid Open — handle Super Productivity mid: links without Automation TCC.
-- Uses `open message://…` (Launch Services → Mail) instead of `tell application "Mail"`.

on open location theURL
	my openMidURL(theURL)
end open location

on run argv
	if (count of argv) ≥ 1 then
		my openMidURL(item 1 of argv)
	end if
end run

on openMidURL(theURL)
	set mid to my messageIdFromMidURL(theURL)
	if mid is "" then error "Forge Mid Open: empty Message-Id"
	set messageURL to "message://%3c" & my encodeURIComponent(mid) & "%3e"
	-- Launch Services; no Apple Events permission required.
	do shell script "/usr/bin/open " & quoted form of messageURL
end openMidURL

on messageIdFromMidURL(theURL)
	set raw to theURL as text
	if raw starts with "mid://" then
		set raw to text 7 thru -1 of raw
	else if raw starts with "mid:" then
		set raw to text 5 thru -1 of raw
	end if
	if raw starts with "/" then set raw to text 2 thru -1 of raw
	set raw to my replaceText("%3C", "", raw)
	set raw to my replaceText("%3c", "", raw)
	set raw to my replaceText("%3E", "", raw)
	set raw to my replaceText("%3e", "", raw)
	set raw to my replaceText("%40", "@", raw)
	set raw to my replaceText("%2B", "+", raw)
	set raw to my replaceText("%2b", "+", raw)
	set raw to my replaceText("%20", " ", raw)
	if raw starts with "<" and raw ends with ">" then
		set raw to text 2 thru -2 of raw
	end if
	return raw
end messageIdFromMidURL

on encodeURIComponent(src)
	-- Encode everything except RFC 3986 unreserved + common Message-Id chars.
	set hex to "0123456789ABCDEF"
	set out to ""
	set raw to src as text
	repeat with i from 1 to length of raw
		set ch to character i of raw
		if ch is in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~@+" then
			set out to out & ch
		else
			set c to id of ch
			set hi to (c div 16) + 1
			set lo to (c mod 16) + 1
			set out to out & "%" & text hi thru hi of hex & text lo thru lo of hex
		end if
	end repeat
	return out
end encodeURIComponent

on replaceText(findText, replaceWith, sourceText)
	set AppleScript's text item delimiters to findText
	set parts to text items of sourceText
	set AppleScript's text item delimiters to replaceWith
	set outText to parts as text
	set AppleScript's text item delimiters to ""
	return outText
end replaceText
