# 5GENT kapsam defteri — nghttp2

Aşamalar: E=envanter (model yok) · T=triaj (hızlı model, alıntı denetimli) · D=derin (tam ajan zinciri, kapılar).
Hiçbir aşama 'açık yok' demek değildir; yalnız 'bu derinlikte bakıldı' demektir.

Özet: {"triaj_sn": 1452, "derin_sn": 0, "derin": [], "aday": 236, "token": 524625, "profil": "nghttp2", "tipler": ["http2-sba"]}

Aşama dağılımı: E=221, T=15

| İşlev | Dosya | Env. | Özellikler | Triaj risk | Alıntı | Aşama |
|---|---|---|---|---|---|---|
| `nghttp2_frame_unpack_altsvc_payload` | lib/nghttp2_frame.c:749 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.30 | 8/8 | T: triaj risk=0.30 |
| `nghttp2_hd_inflate_hd_nv` | lib/nghttp2_hd.c:1931 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.30 | 12/12 | T: triaj risk=0.30 |
| `nghttp2_frame_unpack_goaway_payload` | lib/nghttp2_frame.c:653 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.20 | 9/9 | T: triaj risk=0.20 |
| `nghttp2_frame_unpack_origin_payload` | lib/nghttp2_frame.c:829 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.15 | 10/10 | T: triaj risk=0.15 |
| `nghttp2_hd_huff_decode` | lib/nghttp2_hd_huffman.c:111 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.15 | 7/7 | T: triaj risk=0.15 |
| `nghttp2_frame_altsvc_init` | lib/nghttp2_frame.c:201 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.12 | 9/9 | T: triaj risk=0.12 |
| `nghttp2_frame_pack_settings_payload` | lib/nghttp2_frame.c:501 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.12 | 6/6 | T: triaj risk=0.12 |
| `nghttp2_hd_huff_encode` | lib/nghttp2_hd_huffman.c:45 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.12 | 6/6 | T: triaj risk=0.12 |
| `nghttp2_frame_goaway_init` | lib/nghttp2_frame.c:144 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.10 | 8/8 | T: triaj risk=0.10 |
| `nghttp2_frame_priority_update_init` | lib/nghttp2_frame.c:257 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.10 | 6/6 | T: triaj risk=0.10 |
| `nghttp2_frame_unpack_settings_payload2` | lib/nghttp2_frame.c:527 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.08 | 8/8 | T: triaj risk=0.08 |
| `nghttp2_frame_unpack_priority_update_payload` | lib/nghttp2_frame.c:932 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.08 | 8/8 | T: triaj risk=0.08 |
| `nghttp2_hd_huff_encode_count` | lib/nghttp2_hd_huffman.c:34 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.08 | 5/5 | T: triaj risk=0.08 |
| `nghttp2_check_nonempty_header_name` | lib/nghttp2_helper.c:388 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.05 | 5/5 | T: triaj risk=0.05 |
| `nghttp2_check_header_value` | lib/nghttp2_helper.c:448 | 4 | tampon+uzunluk, ayrıştırıcı adı | 0.03 | 7/7 | T: triaj risk=0.03 |
| `nghttp2_check_header_value_rfc9113` | lib/nghttp2_helper.c:458 | 4 | tampon+uzunluk, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_http_parse_priority` | lib/nghttp2_http.c:598 | 4 | tampon+uzunluk, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `sfparse_parser_init` | lib/sfparse.c:1336 | 4 | tampon+uzunluk, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_extpri_parse_priority` | lib/nghttp2_extpri.c:40 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_goaway_payload2` | lib/nghttp2_frame.c:664 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_altsvc_payload2` | lib/nghttp2_frame.c:775 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_hd` | lib/nghttp2_hd.c:1519 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_hd2` | lib/nghttp2_hd.c:1525 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_hd` | lib/nghttp2_hd.c:1890 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_hd2` | lib/nghttp2_hd.c:1897 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_hd3` | lib/nghttp2_hd.c:1904 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_decode_length` | lib/nghttp2_hd.c:2374 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_check_header_name` | lib/nghttp2_helper.c:368 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_submit_headers` | lib/nghttp2_submit.c:142 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_pack_settings_payload` | lib/nghttp2_submit.c:832 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_pack_settings_payload2` | lib/nghttp2_submit.c:838 | 3 | tampon+uzunluk, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_buf_wrap_init` | lib/nghttp2_buf.c:90 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_bufs_wrap_init` | lib/nghttp2_buf.c:208 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_bufs_add` | lib/nghttp2_buf.c:346 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `hd_inflate_read_len` | lib/nghttp2_hd.c:1698 | 3 | tampon+uzunluk, ayrıştırıcı adı, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_put_uint16be` | lib/nghttp2_helper.c:32 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_put_uint32be` | lib/nghttp2_helper.c:37 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_downcase` | lib/nghttp2_helper.c:122 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_check_method` | lib/nghttp2_helper.c:485 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_check_path` | lib/nghttp2_helper.c:538 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_cpymem` | lib/nghttp2_helper.c:573 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `parse_status_code` | lib/nghttp2_http.c:56 | 3 | tampon+uzunluk, ayrıştırıcı adı, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `parse_uint` | lib/nghttp2_http.c:65 | 3 | tampon+uzunluk, ayrıştırıcı adı, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_mem_realloc` | lib/nghttp2_mem.c:76 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_rcbuf_new2` | lib/nghttp2_rcbuf.c:55 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `inflate_header_block` | lib/nghttp2_session.c:3606 | 3 | tampon+uzunluk, ayrıştırıcı adı, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_add_goaway` | lib/nghttp2_session.c:7525 | 3 | tampon+uzunluk | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_select_next_protocol` | lib/nghttp2_alpn.c:48 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_select_alpn` | lib/nghttp2_alpn.c:61 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_check_authority` | lib/nghttp2_helper.c:563 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_mem_recv` | lib/nghttp2_session.c:5715 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_mem_recv2` | lib/nghttp2_session.c:7393 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_upgrade` | lib/nghttp2_session.c:8198 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_upgrade2` | lib/nghttp2_session.c:8227 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_submit_goaway` | lib/nghttp2_submit.c:192 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_submit_push_promise` | lib/nghttp2_submit.c:223 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_submit_altsvc` | lib/nghttp2_submit.c:435 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_submit_priority_update` | lib/nghttp2_submit.c:603 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_submit_request` | lib/nghttp2_submit.c:700 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_submit_request2` | lib/nghttp2_submit.c:713 | 2 | tampon+uzunluk, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `select_alpn` | lib/nghttp2_alpn.c:31 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_frame_hd` | lib/nghttp2_frame.c:37 | 2 | tampon/dize, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_frame_hd` | lib/nghttp2_frame.c:45 | 2 | tampon/dize, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_ping_init` | lib/nghttp2_frame.c:132 | 2 | tampon/dize, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_extension_init` | lib/nghttp2_frame.c:192 | 2 | tampon/dize, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_headers_payload` | lib/nghttp2_frame.c:422 | 2 | tampon/dize, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_rst_stream_payload` | lib/nghttp2_frame.c:475 | 2 | tampon/dize, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_settings_entry` | lib/nghttp2_frame.c:519 | 2 | tampon/dize, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_push_promise_payload` | lib/nghttp2_frame.c:592 | 2 | tampon/dize, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_ping_payload` | lib/nghttp2_frame.c:617 | 2 | tampon/dize, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_window_update_payload` | lib/nghttp2_frame.c:712 | 2 | tampon/dize, ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `bytes_compar` | lib/nghttp2_frame.c:999 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `memeq` | lib/nghttp2_hd.c:129 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `lookup_token` | lib/nghttp2_hd.c:137 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `encode_length` | lib/nghttp2_hd.c:840 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `decode_length` | lib/nghttp2_hd.c:882 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `emit_string` | lib/nghttp2_hd.c:1001 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `memieq` | lib/nghttp2_http.c:41 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `check_scheme` | lib/nghttp2_http.c:118 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `lws` | lib/nghttp2_http.c:142 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `check_authority` | lib/nghttp2_http.c:168 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `default_malloc` | lib/nghttp2_mem.c:27 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `default_calloc` | lib/nghttp2_mem.c:39 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `default_realloc` | lib/nghttp2_mem.c:45 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `session_recv` | lib/nghttp2_session.c:3277 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `ession_call_on_extension_chunk_recv_callback` | lib/nghttp2_session.c:3396 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `session_mem_recv` | lib/nghttp2_session.c:5720 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_upgrade_internal` | lib/nghttp2_session.c:8134 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `submit_request_shared` | lib/nghttp2_submit.c:684 | 2 | tampon+uzunluk, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_priority_spec` | lib/nghttp2_frame.c:400 | 1 | tampon/dize, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_priority_spec` | lib/nghttp2_frame.c:409 | 1 | tampon/dize, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_priority_payload` | lib/nghttp2_frame.c:452 | 1 | tampon/dize, ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_hd_init` | lib/nghttp2_frame.c:54 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_headers_init` | lib/nghttp2_frame.c:64 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_headers_free` | lib/nghttp2_frame.c:81 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_priority_free` | lib/nghttp2_frame.c:92 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_rst_stream_init` | lib/nghttp2_frame.c:94 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_rst_stream_free` | lib/nghttp2_frame.c:101 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_settings_init` | lib/nghttp2_frame.c:103 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_settings_free` | lib/nghttp2_frame.c:111 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_push_promise_init` | lib/nghttp2_frame.c:115 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_push_promise_free` | lib/nghttp2_frame.c:127 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_ping_free` | lib/nghttp2_frame.c:142 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_goaway_free` | lib/nghttp2_frame.c:156 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_window_update_init` | lib/nghttp2_frame.c:160 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_window_update_free` | lib/nghttp2_frame.c:168 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_trail_padlen` | lib/nghttp2_frame.c:172 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_data_init` | lib/nghttp2_frame.c:183 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_data_free` | lib/nghttp2_frame.c:190 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_extension_free` | lib/nghttp2_frame.c:199 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_altsvc_free` | lib/nghttp2_frame.c:215 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_origin_init` | lib/nghttp2_frame.c:227 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_origin_free` | lib/nghttp2_frame.c:245 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_priority_update_free` | lib/nghttp2_frame.c:271 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_priority_len` | lib/nghttp2_frame.c:282 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_headers` | lib/nghttp2_frame.c:362 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_priority` | lib/nghttp2_frame.c:434 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_rst_stream` | lib/nghttp2_frame.c:457 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_settings` | lib/nghttp2_frame.c:480 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_unpack_settings_payload` | lib/nghttp2_frame.c:512 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_push_promise` | lib/nghttp2_frame.c:557 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_ping` | lib/nghttp2_frame.c:600 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_goaway` | lib/nghttp2_frame.c:622 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_window_update` | lib/nghttp2_frame.c:694 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_altsvc` | lib/nghttp2_frame.c:718 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_origin` | lib/nghttp2_frame.c:799 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_pack_priority_update` | lib/nghttp2_frame.c:904 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_iv_copy` | lib/nghttp2_frame.c:953 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_add_pad` | lib/nghttp2_frame.c:1201 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_init2` | lib/nghttp2_hd.c:730 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_init` | lib/nghttp2_hd.c:754 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_free` | lib/nghttp2_hd.c:798 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_free` | lib/nghttp2_hd.c:802 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_change_table_size` | lib/nghttp2_hd.c:1274 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_change_table_size` | lib/nghttp2_hd.c:1290 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_table_get` | lib/nghttp2_hd.c:1330 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_hd_bufs` | lib/nghttp2_hd.c:1469 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_hd_vec` | lib/nghttp2_hd.c:1557 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_hd_vec2` | lib/nghttp2_hd.c:1563 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_bound` | lib/nghttp2_hd.c:1596 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_new` | lib/nghttp2_hd.c:1623 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_new2` | lib/nghttp2_hd.c:1637 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_del` | lib/nghttp2_hd.c:1669 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `hd_inflate_set_huffman_encoded` | lib/nghttp2_hd.c:1680 | 1 | tampon/dize, ayrıştırıcı adı, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `hd_inflate_read_huff` | lib/nghttp2_hd.c:1740 | 1 | tampon/dize, ayrıştırıcı adı, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `hd_inflate_read` | lib/nghttp2_hd.c:1777 | 1 | tampon/dize, ayrıştırıcı adı, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_end_headers` | lib/nghttp2_hd.c:2302 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_new` | lib/nghttp2_hd.c:2308 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_new2` | lib/nghttp2_hd.c:2320 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_del` | lib/nghttp2_hd.c:2350 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_emit_indname_block` | lib/nghttp2_hd.c:2360 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_emit_newname_block` | lib/nghttp2_hd.c:2365 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_emit_table_size` | lib/nghttp2_hd.c:2370 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_get_num_table_entries` | lib/nghttp2_hd.c:2396 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `ghttp2_hd_deflate_get_table_entry` | lib/nghttp2_hd.c:2401 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `ghttp2_hd_deflate_get_dynamic_table_size` | lib/nghttp2_hd.c:2406 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `ghttp2_hd_deflate_get_max_dynamic_table_size` | lib/nghttp2_hd.c:2411 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_inflate_get_num_table_entries` | lib/nghttp2_hd.c:2415 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `ghttp2_hd_inflate_get_table_entry` | lib/nghttp2_hd.c:2420 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `ghttp2_hd_inflate_get_dynamic_table_size` | lib/nghttp2_hd.c:2425 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `ghttp2_hd_inflate_get_max_dynamic_table_size` | lib/nghttp2_hd.c:2430 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_huff_decode_context_init` | lib/nghttp2_hd_huffman.c:106 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_huff_decode_failure_state` | lib/nghttp2_hd_huffman.c:145 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_get_uint16` | lib/nghttp2_helper.c:42 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_get_uint32` | lib/nghttp2_helper.c:48 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_http_on_header` | lib/nghttp2_http.c:412 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_http_on_request_headers` | lib/nghttp2_http.c:456 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_http_on_response_headers` | lib/nghttp2_http.c:496 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_http_on_trailer_headers` | lib/nghttp2_http.c:524 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_map_each` | lib/nghttp2_map.c:51 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_map_insert` | lib/nghttp2_map.c:234 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_mem_free` | lib/nghttp2_mem.c:64 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_mem_free2` | lib/nghttp2_mem.c:68 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_option_set_max_send_header_block_length` | lib/nghttp2_option.c:107 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_option_set_max_settings` | lib/nghttp2_option.c:129 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_pq_update` | lib/nghttp2_pq.c:154 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_pq_each` | lib/nghttp2_pq.c:170 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_queue_push` | lib/nghttp2_queue.c:45 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_terminate_session_with_reason` | lib/nghttp2_session.c:264 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_client_new` | lib/nghttp2_session.c:668 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_client_new2` | lib/nghttp2_session.c:675 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_client_new3` | lib/nghttp2_session.c:682 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_server_new` | lib/nghttp2_session.c:702 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_server_new2` | lib/nghttp2_session.c:709 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_server_new3` | lib/nghttp2_session.c:716 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_open_stream` | lib/nghttp2_session.c:1227 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_mem_send` | lib/nghttp2_session.c:3190 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_mem_send2` | lib/nghttp2_session.c:3195 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `session_inflate_handle_invalid_connection` | lib/nghttp2_session.c:3566 | 1 | tampon/dize, ayrıştırıcı adı, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_on_request_headers_received` | lib/nghttp2_session.c:4009 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_on_response_headers_received` | lib/nghttp2_session.c:4108 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_on_push_response_headers_received` | lib/nghttp2_session.c:4140 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_on_headers_received` | lib/nghttp2_session.c:4185 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_update_local_settings` | lib/nghttp2_session.c:4466 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_on_settings_received` | lib/nghttp2_session.c:4547 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `inbound_frame_payload_readlen` | lib/nghttp2_session.c:5539 | 1 | tampon/dize, ayrıştırıcı adı, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `inbound_frame_buf_read` | lib/nghttp2_session.c:5553 | 1 | tampon/dize, ayrıştırıcı adı, static (yalnız çağıranı üzerinden) | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_add_ping` | lib/nghttp2_session.c:7485 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_add_settings` | lib/nghttp2_session.c:7630 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_set_stream_user_data` | lib/nghttp2_session.c:7930 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_get_remote_settings` | lib/nghttp2_session.c:8084 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_get_local_settings` | lib/nghttp2_session.c:8109 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `ghttp2_session_get_hd_inflate_dynamic_table_size` | lib/nghttp2_session.c:8421 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `ghttp2_session_get_hd_deflate_dynamic_table_size` | lib/nghttp2_session.c:8426 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_set_user_data` | lib/nghttp2_session.c:8430 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_stream_init` | lib/nghttp2_stream.c:34 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_submit_ping` | lib/nghttp2_submit.c:163 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_submit_settings` | lib/nghttp2_submit.c:217 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_submit_extension` | lib/nghttp2_submit.c:852 | 1 | tampon/dize | - | - | E: envanterde (triaj yapılmadı) |
| `sfparse_parser_param` | lib/sfparse.c:936 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `sfparse_parser_inner_list` | lib/sfparse.c:1015 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `sfparse_parser_dict` | lib/sfparse.c:1166 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `sfparse_parser_list` | lib/sfparse.c:1213 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `sfparse_parser_item` | lib/sfparse.c:1274 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `sfparse_unescape` | lib/sfparse.c:1348 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `sfparse_base64decode` | lib/sfparse.c:1384 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `sfparse_pctdecode` | lib/sfparse.c:1480 | 1 | ayrıştırıcı adı | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_bufs_remove` | lib/nghttp2_buf.c:441 | 0 | tampon/dize, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_bufs_remove_copy` | lib/nghttp2_buf.c:476 | 0 | tampon/dize, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_on_frame_recv_callback` | lib/nghttp2_callbacks.c:63 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_on_invalid_frame_recv_callback` | lib/nghttp2_callbacks.c:69 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_before_frame_send_callback` | lib/nghttp2_callbacks.c:81 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_on_frame_send_callback` | lib/nghttp2_callbacks.c:87 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_on_frame_not_send_callback` | lib/nghttp2_callbacks.c:93 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_on_begin_headers_callback` | lib/nghttp2_callbacks.c:105 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_on_header_callback` | lib/nghttp2_callbacks.c:111 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_on_header_callback2` | lib/nghttp2_callbacks.c:117 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_on_invalid_header_callback` | lib/nghttp2_callbacks.c:123 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_on_invalid_header_callback2` | lib/nghttp2_callbacks.c:129 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_session_callbacks_set_on_begin_frame_callback` | lib/nghttp2_callbacks.c:159 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_debug_vprintf` | lib/nghttp2_debug.c:39 | 0 | tampon/dize, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_priority_init` | lib/nghttp2_frame.c:85 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_frame_headers_payload_nv_offset` | lib/nghttp2_frame.c:290 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_entry_init` | lib/nghttp2_hd.c:504 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_entry_free` | lib/nghttp2_hd.c:521 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |
| `nghttp2_hd_deflate_init` | lib/nghttp2_hd.c:725 | 0 | ayrıştırıcı adı, çağıran yok | - | - | E: envanterde (triaj yapılmadı) |

## Triaj gerekçeleri (risk ≥ 0.4)
