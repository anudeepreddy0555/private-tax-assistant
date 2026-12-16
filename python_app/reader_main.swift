do {
    let text = try readFile(URL(fileURLWithPath:CommandLine.arguments[1]))
    guard text.count <= 100000 else { throw ReaderError.large }
    print(text, terminator:"")
} catch {
    FileHandle.standardError.write(Data((error as? ReaderError ?? .invalid).localizedDescription.utf8))
    exit(1)
}
