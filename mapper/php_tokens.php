<?php
/** Persistent JSON-lines PHP tokenization service. Never executes scanned source. */
function mask_source($source) {
    $tokens = token_get_all($source);
    $masked = ''; $withStrings = '';
    $clean = static function ($s) { return preg_replace('/[^\r\n]/u', ' ', $s); };
    foreach ($tokens as $token) {
        if (is_array($token)) {
            $kind = $token[0]; $value = $token[1];
            $blank = in_array($kind, [T_COMMENT, T_DOC_COMMENT, T_INLINE_HTML, T_OPEN_TAG, T_OPEN_TAG_WITH_ECHO, T_CLOSE_TAG], true);
            $str = $kind === T_CONSTANT_ENCAPSED_STRING || $kind === T_ENCAPSED_AND_WHITESPACE;
        } else { $value = $token; $blank = false; $str = false; }
        $withStrings .= $blank ? $clean($value) : $value;
        $masked .= ($blank || $str) ? $clean($value) : $value;
    }
    return ['code'=>$withStrings, 'symbols'=>$masked];
}
if (in_array('--stream', $argv, true)) {
    while (($line = fgets(STDIN)) !== false) {
        try {
            $request = json_decode($line, true, 512, JSON_THROW_ON_ERROR);
            $result = mask_source($request['source']);
            echo json_encode($result, JSON_INVALID_UTF8_SUBSTITUTE | JSON_UNESCAPED_UNICODE) . "\n";
        } catch (Throwable $e) { echo json_encode(['error'=>'TOKENIZE_FAILED']) . "\n"; }
        flush();
    }
} else {
    echo json_encode(mask_source(stream_get_contents(STDIN)), JSON_INVALID_UTF8_SUBSTITUTE | JSON_UNESCAPED_UNICODE);
}
