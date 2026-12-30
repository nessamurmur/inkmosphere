// Quint 0.35 pipes into tar.extract(options). tar 8 takes the input as an option.
const tar = require("node-tar")
exports.extract = (options) => (input) => tar.extract({ ...options, input })
