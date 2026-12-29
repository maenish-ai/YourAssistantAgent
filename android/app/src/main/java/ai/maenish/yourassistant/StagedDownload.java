package ai.maenish.yourassistant;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.channels.Channels;
import java.nio.channels.SeekableByteChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.function.BooleanSupplier;

/** Finish transport checks before opening a document provider for writing. */
final class StagedDownload {
    private StagedDownload() {}

    interface Transfer {
        void receive(OutputStream output) throws IOException, ApiClient.ApiException;
    }

    interface Destination {
        OutputStream open() throws IOException;
    }

    private static java.security.MessageDigest sha256() throws IOException {
        try {
            return java.security.MessageDigest.getInstance("SHA-256");
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
    }

    /** Read at most the reviewed length plus one byte, even for a streaming provider. */
    static void verifySaved(InputStream input, long size, String expectedDigest,
                            BooleanSupplier cancelled) throws IOException {
        if (input == null || size < 0 || expectedDigest == null) throw new IOException("Missing receipt");
        java.security.MessageDigest digest = sha256();
        byte[] buffer = new byte[65536];
        long remaining = size;
        while (remaining > 0) {
            if (cancelled.getAsBoolean()) throw new IOException("Cancelled");
            int count = input.read(buffer, 0, (int) Math.min(remaining, buffer.length));
            if (count <= 0) throw new IOException("Incomplete saved document");
            digest.update(buffer, 0, count);
            remaining -= count;
        }
        if (cancelled.getAsBoolean() || input.read() != -1
                || !RelayCrypto.hex(digest.digest()).equals(expectedDigest)) {
            throw new IOException("Saved document did not match the preview");
        }
    }

    static void save(File cache, long listedSize, Transfer transfer, Destination destination,
                     BooleanSupplier cancelled) throws IOException, ApiClient.ApiException {
        save(cache, listedSize, null, transfer, destination, cancelled);
    }

    static void save(File cache, long listedSize, String expectedDigest, Transfer transfer,
                     Destination destination, BooleanSupplier cancelled) throws IOException, ApiClient.ApiException {
        if (cancelled.getAsBoolean()) throw new IOException("Cancelled");
        Path temp = Files.createTempFile(cache.toPath(), "download-", ".part");
        try (SeekableByteChannel channel = Files.newByteChannel(temp,
                StandardOpenOption.READ, StandardOpenOption.WRITE, StandardOpenOption.DELETE_ON_CLOSE)) {
            OutputStream staged = Channels.newOutputStream(channel);
            if (expectedDigest == null) {
                transfer.receive(staged);
            } else {
                java.security.MessageDigest digest = sha256();
                transfer.receive(new java.security.DigestOutputStream(staged, digest));
                if (!RelayCrypto.hex(digest.digest()).equals(expectedDigest)) {
                    throw new ApiClient.ApiException("تغيّر محتوى الأرشيف. أعد فحص المشروع من المحادثة.");
                }
            }
            long size = channel.size();
            if (listedSize >= 0 && size != listedSize) {
                throw new ApiClient.ApiException("تغيّر حجم الملف. حدّث المجلد وأعد الاختيار.");
            }
            channel.position(0);
            InputStream input = Channels.newInputStream(channel);
            byte[] buffer = new byte[65536];
            if (cancelled.getAsBoolean()) throw new IOException("Cancelled");
            try (OutputStream output = destination.open()) {
                if (output == null) throw new IOException("No destination");
                int count;
                long copied = 0;
                while ((count = input.read(buffer)) != -1) {
                    if (cancelled.getAsBoolean()) throw new IOException("Cancelled");
                    output.write(buffer, 0, count);
                    copied += count;
                }
                if (copied != size) throw new IOException("Incomplete copy");
            }
        } finally {
            Files.deleteIfExists(temp);
        }
    }
}
