import pytest

from ble_monitor import decode_dabble_packet, print_received


def packet(action: int, dpad: int) -> bytes:
    return bytes((0xFF, 0x01, 0x01, 0x01, 0x02, action, dpad, 0x00))


def test_decodes_combined_action_and_dpad_buttons() -> None:
    assert decode_dabble_packet(packet(0x14, 0x09)) == (
        "UP + RIGHT + TRIANGLE + X"
    )


def test_decodes_all_buttons_released() -> None:
    assert decode_dabble_packet(packet(0, 0)) == "RELEASED"


@pytest.mark.parametrize(
    "raw",
    [
        b"\xFF\x01\x01",
        b"\x00\x01\x01\x01\x02\x04\x01\x00",
        b"\xFF\x01\x01\x01\x02\x04\x01\x01",
    ],
)
def test_rejects_malformed_frames(raw: bytes) -> None:
    assert decode_dabble_packet(raw) is None


def test_prints_hex_ascii_and_decoded_buttons(capsys) -> None:
    print_received(packet(0x04, 0x01))

    assert capsys.readouterr().out == (
        "Received: FF 01 01 01 02 04 01 00 | ASCII: ........ "
        "| Buttons: UP + TRIANGLE\n"
    )
