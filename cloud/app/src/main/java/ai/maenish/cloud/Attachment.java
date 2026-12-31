package ai.maenish.cloud;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;

final class Attachment {
    static final int LIMIT=4*1024*1024;

    static byte[] read(InputStream input, long length) throws IOException {
        if (length < -1 || length == 0 || length > LIMIT) throw new IOException();
        if (length > 0) {
            byte[] data=new byte[(int)length];
            for (int offset=0; offset<data.length;) {
                int n=input.read(data,offset,data.length-offset);
                if (n<=0) throw new IOException();
                offset+=n;
            }
            if (input.read()!=-1) throw new IOException();
            return data;
        }
        // Preserve support for chunked downloads through an owner's gateway.
        ByteArrayOutputStream data=new ByteArrayOutputStream();
        byte[] block=new byte[8192];
        int count;
        while ((count=input.read(block))!=-1) {
            if (count==0 || data.size()+count>LIMIT) throw new IOException();
            data.write(block,0,count);
        }
        if (data.size()==0) throw new IOException();
        return data.toByteArray();
    }
}
