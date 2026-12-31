import com.android.apksig.ApkSigner;
import com.android.apksig.ApkVerifier;
import java.io.*;
import java.nio.file.*;
import java.security.*;
import java.security.cert.X509Certificate;
import java.util.*;

class Sign {
    static String digest(byte[] bytes) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }

    static char[] password() throws IOException {
        if (System.console()!=null) return System.console().readPassword("Personal signing password: ");
        if ("true".equals(System.getenv("GITHUB_ACTIONS")))
            return new BufferedReader(new InputStreamReader(System.in)).readLine().toCharArray();
        throw new IOException("Open an interactive terminal.");
    }

    static void initialize(Path store, char[] password) throws Exception {
        if (Files.exists(store,LinkOption.NOFOLLOW_LINKS)) throw new IOException("Key already exists. Use update.");
        if (password.length<12) throw new IOException("Choose at least 12 characters.");
        if (System.console()!=null) {
            char[] confirm=System.console().readPassword("Repeat password: ");
            boolean same=Arrays.equals(password,confirm);
            Arrays.fill(confirm,'\0');
            if (!same) throw new IOException("Passwords differ.");
        }
        Files.createDirectories(store.getParent());
        Path tmp=Files.createTempDirectory(store.getParent(),"key-");
        Path pending=tmp.resolve("owner.p12");
        try {
            String tool=File.separatorChar=='/'?"keytool":"keytool.exe";
            ProcessBuilder keygen=new ProcessBuilder(Path.of(System.getProperty("java.home"),"bin",tool).toString(),
                "-genkeypair","-alias","maenish","-keyalg","RSA","-keysize","3072","-validity","10000",
                "-storetype","PKCS12","-keystore",pending.toString(),"-storepass:env","LOCAL_KEY_PASSWORD",
                "-dname","CN=Maenish Personal","-noprompt");
            keygen.environment().put("LOCAL_KEY_PASSWORD",new String(password));
            if (keygen.inheritIO().start().waitFor()!=0) throw new IOException("Key generation failed");
            Files.move(pending,store);
            System.out.println("Keep an offline backup of "+store+" and save the password separately.");
        } finally {
            Files.deleteIfExists(pending);
            Files.deleteIfExists(tmp);
        }
    }

    public static void main(String[] args) throws Exception {
        if(args.length!=1 || !Set.of("first","update").contains(args[0])) throw new IOException("Use first or update.");
        Path input=Path.of("owner-unsigned.apk"), output=Path.of("Maenish-Personal.apk");
        Path store=Path.of(System.getProperty("user.home"),".maenish-android","owner.p12");
        if (!digest(Files.readAllBytes(input)).equals(Files.readString(Path.of("owner.sha256")).trim()))
            throw new IOException("Unexpected APK checksum.");
        if (Files.exists(output,LinkOption.NOFOLLOW_LINKS)) throw new IOException("Output already exists. Use a fresh directory.");
        if (args[0].equals("update") && !Files.isRegularFile(store,LinkOption.NOFOLLOW_LINKS))
            throw new IOException("Restore your original owner.p12 before updating.");
        char[] pass=password();
        try {
            if (args[0].equals("first")) initialize(store,pass);
            KeyStore keys=KeyStore.getInstance("PKCS12");
            try(InputStream in=Files.newInputStream(store)) { keys.load(in,pass); }
            var cert=(X509Certificate)keys.getCertificate("maenish");
            cert.checkValidity();
            var signer=new ApkSigner.SignerConfig.Builder("maenish",(PrivateKey)keys.getKey("maenish",pass),List.of(cert)).build();
            Path tmp=Files.createTempFile(Path.of("."),"verified-",".apk");
            try {
                new ApkSigner.Builder(List.of(signer)).setInputApk(input.toFile()).setOutputApk(tmp.toFile())
                    .setV1SigningEnabled(false).setV2SigningEnabled(true).setV3SigningEnabled(true)
                    .setV4SigningEnabled(false).build().sign();
                var result=new ApkVerifier.Builder(tmp.toFile()).build().verify();
                if(!result.isVerified() || !result.isVerifiedUsingV2Scheme() ||
                    !result.getSignerCertificates().equals(List.of(cert))) throw new IOException("APK verification failed.");
                Files.move(tmp,output);
                System.out.println("Verified signer SHA-256 "+digest(cert.getEncoded()));
                System.out.println("Install "+output);
            } finally { Files.deleteIfExists(tmp); }
        } finally { Arrays.fill(pass,'\0'); }
    }
}
