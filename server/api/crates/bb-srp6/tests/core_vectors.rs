//! Known-answer vectors produced by the CORE's own SRP6 (`core-kat/srp6_kat make <user> <pass>`, linked against
//! libcommon.a of the pinned CoA build, 2026-11-11). Each line: input user, input password, upper-cased user as the
//! core wrote it, salt hex, verifier hex (bytes as stored in `account.salt` / `account.verifier`).
//! The Rust port must reproduce every verifier byte-for-byte from the same salt.

use bb_srp6::{calculate_verifier, upper_only_latin, verify_password};

const VECTORS: &[(&str, &str, &str, &str, &str)] = &[
    (
        "bbtest",
        "Forge-Lit-42",
        "BBTEST",
        "3B3BD4F59D29F73F369FFB0E8CFBF02A921F0A41346FEFAD8480C860277EC662",
        "68938A1716713074DCFA1946F978449D96E9CEC1E8F71170C5273A593E8BF85B",
    ),
    (
        "BBTESTKAT01",
        "a",
        "BBTESTKAT01",
        "52B2F90E884189B665AE8AF397FC721E0F807E0D9994A92CF9296FFB2FD9DD45",
        "AE072987B11D835C90A374DF20E66F267EA31CB3DB5ADBBB13F62D02A567FE24",
    ),
    (
        "bbtestkat0123456",
        "1234567890123456",
        "BBTESTKAT0123456",
        "5BA8F013F34547C8CB497C03E947A4430F0BC25083554FC8CA9EC9F1AE152136",
        "C294EBF2FCC6F027EA1C0156A544C31C70E73C369955CFD8FC4C7CF9B751283E",
    ),
    (
        "ABCDEFGHIJKLMNOPQ",
        "p@ss:w0rd!~",
        "ABCDEFGHIJKLMNOPQ",
        "A134D23457DF091E1BD00216AA992156B7C3B98354139ECF3A180428DC543F13",
        "AD2D911DC5AC891D3486696F33A5E5ACF772E2C209BECBBB743594F3F08C3C7E",
    ),
    (
        "bbtestäkat",
        "sécrêt-ÄÖ",
        "BBTESTäKAT",
        "B780C7C3EDE64B0EFDF60409D77FFD34CC7C9C7419C00061370C67AB59718382",
        "69E2099ECE163C5FC5345D243524D41B4C9E92A793E10444DF635AA867F3152F",
    ),
    (
        "x",
        "y",
        "X",
        "B0897EB628E74589E42023CA31D816FBFB5612473A77FEC4D457F4D5638C361B",
        "591F58AFF6DF3465119D9C4EE14B29320D4179AD75B9E60B1766B1BEB5117E60",
    ),
];

fn arr(h: &str) -> [u8; 32] {
    let mut a = [0u8; 32];
    hex::decode_to_slice(h, &mut a).unwrap();
    a
}

#[test]
fn rust_port_reproduces_core_verifiers_byte_for_byte() {
    for (user, pass, core_user, salt, verifier) in VECTORS {
        assert_eq!(&upper_only_latin(user), core_user, "upper-casing of {user}");
        let v = calculate_verifier(&upper_only_latin(user), &upper_only_latin(pass), &arr(salt));
        assert_eq!(hex::encode_upper(v), *verifier, "verifier for {user}");
        assert!(verify_password(user, pass, &arr(salt), &arr(verifier)));
        assert!(!verify_password(user, "wrong", &arr(salt), &arr(verifier)));
    }
}
