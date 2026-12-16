// 局域网 HTTP 页面也可使用。逐块读取，避免一次将大文件全部载入内存。
async function fileHash(file) {
    const hash = sha256.create();
    const chunk = 1024 * 1024;
    for (let offset = 0; offset < file.size; offset += chunk) {
        const part = file.slice(offset, offset + chunk);
        hash.update(new Uint8Array(await part.arrayBuffer()));
    }
    return hash.hex();
}
