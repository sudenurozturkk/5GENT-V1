// 5GENT düz (modelsiz) go-fuzz harness'i: free5gc/nas. Kopyada message/ dizinine konur; asıl ağaca konmaz.
// AMF'nin çağırdığı giriş noktaları: message.Parse(payload, sc) ve gömülü konteynerler için message.ParseGMM.
// Bu işlevler paniği recover ile "...(): panic: <yığın>" hatasına çevirir; fuzz motorunun görmesi için bu hata
// yeniden paniğe dönüştürülür (yığın metni korunur: suçlu çerçeve oradan okunur).
package message_test

import (
	"strings"
	"testing"

	"github.com/free5gc/nas/message"
)

func duzYakala(err error) {
	if err != nil && strings.Contains(err.Error(), "): panic: ") {
		panic("FIVEGENT_GERI_KAZANILMIS_PANIK " + err.Error())
	}
}

func FuzzDuzNAS(f *testing.F) {
	f.Add([]byte{0x7e, 0x00, 0x41, 0x79, 0x00, 0x0d, 0x01, 0x02, 0xf8, 0x39, 0xf0, 0xff, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x10})
	f.Fuzz(func(t *testing.T, d []byte) {
		_, err := message.Parse(d, nil)
		duzYakala(err)
		_, err = message.ParseGMM(d)
		duzYakala(err)
		_, err = message.ParseGSM(d)
		duzYakala(err)
	})
}
