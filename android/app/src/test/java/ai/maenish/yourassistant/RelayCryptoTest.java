package ai.maenish.yourassistant;
import org.junit.Test;
import java.nio.charset.StandardCharsets;
import java.io.IOException;
import static org.junit.Assert.*;

public class RelayCryptoTest {
    @Test public void rejectsNonCanonicalBase64Url() {
        assertArrayEquals(new byte[0], RelayCrypto.decode(""));
        assertArrayEquals("relay payload".getBytes(StandardCharsets.UTF_8),
                RelayCrypto.decode(RelayCrypto.encode("relay payload".getBytes(StandardCharsets.UTF_8))));
        for (String malformed : new String[]{"A", "A=", "AA+/", "A".repeat(21) + "B"}) {
            try {
                RelayCrypto.decode(malformed);
                fail("non-canonical base64url accepted: " + malformed);
            } catch (IllegalArgumentException expected) { }
        }
    }

    @Test public void base64urlRoundTripsAcrossAllPaddingBoundaries() {
        for (int size = 0; size <= 256; size++) {
            byte[] raw = new byte[size];
            for (int index = 0; index < size; index++) raw[index] = (byte) ((index * 37 + size) & 0xff);
            assertArrayEquals(raw, RelayCrypto.decode(RelayCrypto.encode(raw)));
        }
    }

    @Test public void matchesPythonEnvelopeVector()throws Exception{
        RelayCrypto keys=new RelayCrypto("A".repeat(43));
        assertEquals("ec5631b9363f44ff891f50059b369184",keys.channel);
        assertEquals("01gtYqevY0uUgT4MmagzkjM0CoK1sbtbai4NFb1UoCQ",keys.phoneAuth);
        byte[] ciphertext=keys.encrypt("request","test-request-0001","hello".getBytes(StandardCharsets.UTF_8),new byte[12]);
        assertEquals("xcmoYpEA9_xu_a66Kxcx3Aq2p0VI",RelayCrypto.encode(ciphertext));
        assertEquals("hello",new String(keys.decrypt("request","test-request-0001",ciphertext,new byte[12]),StandardCharsets.UTF_8));
    }
    @Test public void rejectsChangedDirectionIdAndData()throws Exception{
        RelayCrypto keys=new RelayCrypto("B".repeat(43));byte[] nonce=RelayCrypto.nonce();byte[] sealed=keys.encrypt("request","request-00000001",new byte[]{1,2,3},nonce);
        try{keys.decrypt("response","request-00000001",sealed,nonce);fail("wrong direction accepted");}catch(javax.crypto.AEADBadTagException expected){}
        try{keys.decrypt("request","request-00000002",sealed,nonce);fail("wrong ID accepted");}catch(javax.crypto.AEADBadTagException expected){}
        sealed[0]^=1;
        try{keys.decrypt("request","request-00000001",sealed,nonce);fail("tampering accepted");}catch(javax.crypto.AEADBadTagException expected){}
    }
    @Test public void roleSecretsAreNotEncryptionKeys()throws Exception{
        RelayCrypto keys=new RelayCrypto("C".repeat(43));
        assertNotEquals(keys.phoneAuth,keys.desktopAuth);
        assertNotEquals(keys.phoneAuth,RelayCrypto.encode(RelayCrypto.derive("encryption","C".repeat(43))));
    }
    @Test public void transientRetryIsBoundedAndUsesTheSameOperation()throws Exception{
        int[] calls={0};java.util.List<Long> delays=new java.util.ArrayList<>();
        String result=RelayTransport.retryTransient(()->{
            calls[0]++;if(calls[0]<3)throw new IOException("connection lost");return "original request";
        },delays::add);
        assertEquals("original request",result);assertEquals(3,calls[0]);
        assertEquals(java.util.Arrays.asList(250L,500L),delays);
    }
    @Test public void tlsFailureIsNeverRetriedOrIgnored()throws Exception{
        int[] calls={0};
        try{
            RelayTransport.retryTransient(()->{calls[0]++;throw new javax.net.ssl.SSLHandshakeException("identity failure");},millis->{});
            fail("TLS failure was swallowed");
        }catch(javax.net.ssl.SSLHandshakeException expected){assertEquals(1,calls[0]);}
    }
}
