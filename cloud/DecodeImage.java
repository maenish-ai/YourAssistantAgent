import java.awt.image.BufferedImage;
import java.io.*;
import javax.imageio.*;
import javax.imageio.stream.*;

class DecodeImage {
    public static void main(String[] args) throws Exception {
        try (ImageInputStream input = new MemoryCacheImageInputStream(System.in)) {
            ImageReader decoder = ImageIO.getImageReadersByFormatName("JPEG").next();
            try {
                decoder.setInput(input, true, true);
                decoder.addIIOReadWarningListener((reader, warning) -> {
                    throw new IllegalArgumentException("JPEG decoder warning");
                });
                if (decoder.getWidth(0)!=512 || decoder.getHeight(0)!=512)
                    throw new IOException("Unexpected image dimensions");
                BufferedImage image = decoder.read(0);
                BufferedImage output = new BufferedImage(512,512,BufferedImage.TYPE_INT_ARGB);
                output.setRGB(0,0,512,512,image.getRGB(0,0,512,512,null,0,512),0,512);
                ImageIO.setUseCache(false);
                if (!ImageIO.write(output,"PNG",System.out)) throw new IOException("PNG encoding failed");
            } finally { decoder.dispose(); }
        }
    }
}
