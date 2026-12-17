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

    static void save(File cache, long listedSize, Transfer transfer, Destination destination,
                     BooleanSupplier cancelled) throws IOException, ApiClient.ApiException {
        if (cancelled.getAsBoolean()) throw new IOException("Cancelled");
        Path temp = Files.createTempFile(cache.toPath(), "download-", ".part");
        try (SeekableByteChannel channel = Files.newByteChannel(temp,
                StandardOpenOption.READ, StandardOpenOption.WRITE, StandardOpenOption.DELETE_ON_CLOSE)) {
            transfer.receive(Channels.newOutputStream(channel));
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
