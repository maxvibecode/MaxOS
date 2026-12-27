// SPDX-License-Identifier: GPL-3.0-or-later
// Turns a virtual machine into a laptop: a battery and a power cable for QEMU's -acpitable.
// What they say stands in three bytes of the clock's memory, so that a test can change it while
// the computer runs (tests/devices.py). A new virtual machine has zeros there, which means a full battery:
//   0x60  what is missing from the battery, in percent
//   0x61  1 = the cable is not plugged in
//   0x62  1 = the battery is being charged
DefinitionBlock ("", "SSDT", 2, "MAXOS", "LAPTOP", 1)
{
    Scope (\_SB)
    {
        OperationRegion (CMIO, SystemIO, 0x70, 2)
        Field (CMIO, ByteAcc, NoLock, Preserve) { IDX, 8, DAT, 8 }
        IndexField (IDX, DAT, ByteAcc, NoLock, Preserve)
        {
            Offset (0x60),
            GONE, 8,
            OFFL, 8,
            CHRG, 8
        }

        Device (ADP0)
        {
            Name (_HID, "ACPI0003")
            Name (_PCL, Package () { \_SB })
            Method (_STA, 0, NotSerialized) { Return (0x0F) }
            Method (_PSR, 0, NotSerialized)
            {
                If (OFFL) { Return (Zero) }
                Return (One)
            }
        }

        Device (BAT0)
        {
            Name (_HID, EisaId ("PNP0C0A"))
            Name (_PCL, Package () { \_SB })
            Method (_STA, 0, NotSerialized) { Return (0x1F) }
            // Amperes, 5000 mAh when it was new, 4600 mAh now
            Method (_BIF, 0, NotSerialized)
            {
                Return (Package () { One, 5000, 4600, One, 11400, 460, 138, 46, 46, "Pretend", "1", "LION", "MaxOS" })
            }
            Method (_BST, 0, Serialized)
            {
                Name (STAT, Package () { Zero, 1500, 4600, 11400 })
                Local0 = Zero
                If (OFFL) { Local0 = One }
                ElseIf (CHRG) { Local0 = 2 }
                STAT [Zero] = Local0
                If (Local0) { STAT [One] = 1500 } Else { STAT [One] = Zero }
                Local1 = GONE
                If (Local1 > 100) { Local1 = 100 }
                STAT [2] = (100 - Local1) * 46
                Return (STAT)
            }
        }
    }
}
