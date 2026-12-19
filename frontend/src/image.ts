/**
 * Photos for image questions (9f, D-093): which files are allowed, and turning one
 * into text for the server. The server checks the same rules again (qa/image.py),
 * from the file's own first bytes, so a renamed file can't slip through.
 */

/** The same limits as the server's config.IMAGE_TYPES and IMAGE_MAX_BYTES. */
export const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp']
export const IMAGE_MAX_BYTES = 5 * 1024 * 1024

/** What the "+" button's file picker offers. */
export const IMAGE_ACCEPT = IMAGE_TYPES.join(',')

/** Asked when a photo is sent with no question typed (the server uses the same words). */
export const DEFAULT_IMAGE_QUESTION = 'What is in this picture?'

/** Why this file can't be used, or null if it can. */
export function imageProblem(file: { type: string; size: number }): string | null {
  if (!IMAGE_TYPES.includes(file.type)) return 'Only JPG, PNG or WebP photos can be used.'
  if (file.size === 0) return 'The photo is empty.'
  if (file.size > IMAGE_MAX_BYTES) return `The photo is too large: ${(file.size / 1e6).toFixed(1)} MB (at most 5 MB).`
  return null
}

/** A file size in words: "850 KB" below 1 MB, "2.4 MB" above. */
export function fileSize(bytes: number): string {
  return bytes < 1e6 ? `${Math.max(1, Math.round(bytes / 1e3))} KB` : `${(bytes / 1e6).toFixed(1)} MB`
}

/** The file's bytes as base64 text (the server reads it from JSON). Only in the browser. */
export function readAsBase64(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    // A "data URL" looks like "data:image/png;base64,iVBOR...": keep only what follows the comma.
    reader.onload = () => resolve(String(reader.result).split(',', 2)[1] ?? '')
    reader.onerror = () => reject(new Error('The photo could not be read.'))
    reader.readAsDataURL(file)
  })
}
