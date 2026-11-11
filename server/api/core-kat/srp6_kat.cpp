// Known-answer harness for bb-api (P16.5): links the CORE's own SRP6 (libcommon.a of the pinned CoA build), so
// bb-api's Rust port can be checked byte-for-byte against the real implementation. Built by
// `server/scripts/85-api.sh kat-build`; used by `crates/bb-api/tests/core_srp6.rs` (env BB_SRP6_KAT).
//
//   srp6_kat upper <s>                       -> Utf8ToUpperOnlyLatin(s)
//   srp6_kat make  <user> <pass>             -> "<USER> <salt hex> <verifier hex>"   (MakeRegistrationData)
//   srp6_kat check <user> <pass> <salt> <v>  -> "OK" | "FAIL"                        (CheckLogin)
//   srp6_kat server <USER> <salt> <v>        -> prints "B <hex>", reads "<A hex> <M1 hex>" from stdin,
//                                               prints "OK <K hex> <M2 hex>" | "FAIL"  (VerifyChallengeResponse)
// Hex = the bytes in memory order (ByteArrayToHexStr without reverse), i.e. what is stored in account.salt/verifier.
// user/pass are upper-cased with the core's Utf8ToUpperOnlyLatin first, as AccountMgr::CreateAccount does.
#include "SRP6.h"
#include "Util.h"
#include <iostream>
#include <string>

using SRP6 = Acore::Crypto::SRP6;

int main(int argc, char** argv)
{
    if (argc < 3)
    {
        std::cerr << "usage: srp6_kat upper|make|check|server ...\n";
        return 2;
    }
    std::string const mode = argv[1];
    if (mode == "upper")
    {
        std::string s = argv[2];
        Utf8ToUpperOnlyLatin(s);
        std::cout << s << '\n';
        return 0;
    }
    if (mode == "make" && argc == 4)
    {
        std::string u = argv[2], p = argv[3];
        Utf8ToUpperOnlyLatin(u);
        Utf8ToUpperOnlyLatin(p);
        auto [salt, verifier] = SRP6::MakeRegistrationData(u, p);
        std::cout << u << ' ' << ByteArrayToHexStr(salt) << ' ' << ByteArrayToHexStr(verifier) << '\n';
        return 0;
    }
    if (mode == "check" && argc == 6)
    {
        std::string u = argv[2], p = argv[3];
        Utf8ToUpperOnlyLatin(u);
        Utf8ToUpperOnlyLatin(p);
        auto salt = HexStrToByteArray<SRP6::SALT_LENGTH>(argv[4]);
        auto verifier = HexStrToByteArray<SRP6::VERIFIER_LENGTH>(argv[5]);
        std::cout << (SRP6::CheckLogin(u, p, salt, verifier) ? "OK" : "FAIL") << '\n';
        return 0;
    }
    if (mode == "server" && argc == 5)
    {
        std::string u = argv[2];
        Utf8ToUpperOnlyLatin(u);
        auto salt = HexStrToByteArray<SRP6::SALT_LENGTH>(argv[3]);
        auto verifier = HexStrToByteArray<SRP6::VERIFIER_LENGTH>(argv[4]);
        SRP6 srp(u, salt, verifier);
        std::cout << "B " << ByteArrayToHexStr(srp.B) << std::endl;
        std::string aHex, mHex;
        if (!(std::cin >> aHex >> mHex))
            return 3;
        auto A = HexStrToByteArray<SRP6::EPHEMERAL_KEY_LENGTH>(aHex);
        auto M1 = HexStrToByteArray<Acore::Crypto::SHA1::DIGEST_LENGTH>(mHex);
        if (auto K = srp.VerifyChallengeResponse(A, M1))
            std::cout << "OK " << ByteArrayToHexStr(*K) << ' ' << ByteArrayToHexStr(SRP6::GetSessionVerifier(A, M1, *K)) << std::endl;
        else
            std::cout << "FAIL" << std::endl;
        return 0;
    }
    std::cerr << "bad arguments\n";
    return 2;
}
