// Disposable local proof of key custody. No representation of the private key is exported.
import CryptoKit
import Foundation
print("SecureEnclave.isAvailable", SecureEnclave.isAvailable)
if SecureEnclave.isAvailable {
    let signing = try SecureEnclave.P256.Signing.PrivateKey()
    let challenge = Data(("libra2/030/custody/" + UUID().uuidString).utf8)
    let signature = try signing.signature(for: challenge)
    let checking = try P256.Signing.PublicKey(x963Representation: signing.publicKey.x963Representation)
    guard checking.isValidSignature(signature, for: challenge),
          !checking.isValidSignature(signature, for: challenge + Data([1])) else {exit(1)}
    print("PASS disposable challenge and altered challenge")
    print([challenge, checking.x963Representation, signature.derRepresentation].map { $0.base64EncodedString() }.joined(separator: " "))
} else {print("BLOCKED")}
