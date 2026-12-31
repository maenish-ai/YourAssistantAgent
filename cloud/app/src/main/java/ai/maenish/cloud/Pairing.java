package ai.maenish.cloud;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.security.MessageDigest;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

final class Pairing {
    static boolean valid(String code) {
        return code.matches("(?:m1[.][a-f0-9]{64}[.])?[A-Za-z0-9_-]{32,128}");
    }

    static String secret(String code) {
        return code.substring(code.lastIndexOf('.') + 1);
    }

    static void authorize(HttpURLConnection connection, String code) throws Exception {
        if (!(connection instanceof HttpsURLConnection) || !valid(code)) throw new IOException();
        if (code.startsWith("m1.")) {
            final byte[] expected = new byte[32];
            for (int i=0; i<32; i++) expected[i]=(byte)Integer.parseInt(code.substring(3+2*i,5+2*i),16);
            X509TrustManager trust = new X509TrustManager() {
                public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
                public void checkClientTrusted(X509Certificate[] chain,String auth) throws CertificateException {
                    throw new CertificateException();
                }
                public void checkServerTrusted(X509Certificate[] chain,String auth) throws CertificateException {
                    if (chain==null || chain.length==0) throw new CertificateException();
                    chain[0].checkValidity();
                    try {
                        byte[] actual=MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded());
                        if (!MessageDigest.isEqual(expected,actual)) throw new CertificateException();
                    } catch (java.security.NoSuchAlgorithmException e) { throw new CertificateException(e); }
                }
            };
            SSLContext context=SSLContext.getInstance("TLS");
            context.init(null,new TrustManager[]{trust},null);
            // Only this connection uses the owner-provided pin. Keep platform hostname checks.
            ((HttpsURLConnection)connection).setSSLSocketFactory(context.getSocketFactory());
        }
        connection.setRequestProperty("Authorization","Bearer "+secret(code));
    }
}
