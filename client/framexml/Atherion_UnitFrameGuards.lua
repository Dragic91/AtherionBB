-- Atherion: leaving a vehicle (the Azzar Faire kart) raised a Lua error in UnitFrame.lua UnitFrameEnergyBar_Update:
-- while the player frame still points at the vehicle, UnitClassMask returns nil and bit.contains(DEFAULT, nil) fails
-- (seen in game 2026-11-25, docs/systems/AZZAR-FAIRE-INGAME.md Run 2). UnitFrameRageBar_Update in the same file already
-- hides its bar when the unit has no class mask; this gives the energy bar the same guard. UnitFrame.lua is a CoA file
-- in patch-B and stays unchanged.
-- Our own code, shipped in Data\patch-ZYBB.MPQ as Interface\FrameXML\Atherion_UnitFrameGuards.lua (last in FrameXML.toc,
-- so it loads after UnitFrame.lua).

local energyBarUpdate = UnitFrameEnergyBar_Update

if type(energyBarUpdate) == "function" then
    function UnitFrameEnergyBar_Update(statusbar, unit)
        if statusbar and not statusbar.lockValues and not UnitClassMask(statusbar.unit) then
            statusbar:Hide()
            return
        end
        return energyBarUpdate(statusbar, unit)
    end
end
