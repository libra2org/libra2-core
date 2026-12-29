// Non-persistent capability probe. No keychain insertion or attestation claim.
import Foundation
import CryptoKit
if SecureEnclave.isAvailable {
    do {
        let sk = try SecureEnclave.P256.Signing.PrivateKey()
        let challenge = Data(UUID().uuidString.utf8)
        let signature = try sk.signature(for: challenge)
        print("hardware challenge verified locally", sk.publicKey.isValidSignature(signature, for: challenge))
    } catch { print("hardware operation unavailable", error.localizedDescription) }
} else { print("Secure Enclave unavailable") }
print("Independent custody and runtime attestation unqualified")
