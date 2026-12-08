// 5GENT düz (modelsiz) go-fuzz harness'i: free5gc/ngap (+ gömülü aper). Kopyada modül köküne konur.
// AMF, SCTP okuma goroutine'inde (ExtractUEID) ve işçi goroutine'inde (Dispatch) yalnız message.Parse çağırır;
// harness de yalnız onu çağırır (yeniden kodlama yok: AMF alınan mesajı yeniden kodlamaz).
package ngap_test

import (
	"testing"

	"github.com/free5gc/ngap/message"
)

func FuzzDuzNGAP(f *testing.F) {
	f.Add([]byte{0x00, 0x15, 0x00, 0x00})
	f.Fuzz(func(t *testing.T, d []byte) {
		_, _ = message.Parse(d)
	})
}
