import com.android.apksig.ApkSigner;
import com.android.apksig.ApkVerifier;
import java.io.File;
import java.io.FileInputStream;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.cert.X509Certificate;
import java.util.List;

/** This build uses only its dedicated local test identity. Never use a release key. */
public class SignTestBuild {
    public static void main(String[] args) throws Exception {
        KeyStore store = KeyStore.getInstance("PKCS12");
        char[] pass = "android".toCharArray();
        try (var stream = new FileInputStream(args[0])) {
            store.load(stream, pass);
        }
        var key = (PrivateKey)store.getKey("paper-test", pass);
        var cert = (X509Certificate)store.getCertificate("paper-test");
        var identity = new ApkSigner.SignerConfig.Builder("paper-test", key, List.of(cert)).build();
        var target = new File(args[2]);
        new ApkSigner.Builder(List.of(identity)).setInputApk(new File(args[1])).setOutputApk(target)
            .setV1SigningEnabled(false).setV2SigningEnabled(true).setV3SigningEnabled(true)
            .setV4SigningEnabled(false).build().sign();
        var check = new ApkVerifier.Builder(target).build().verify();
        if (!check.isVerified() || !check.isVerifiedUsingV3Scheme() ||
                !check.getSignerCertificates().equals(List.of(cert))) {
            throw new IllegalStateException("APK verification failed " + check.getAllErrors());
        }
        System.out.println("Android test APK signature verified, v3, one signer");
    }
}
