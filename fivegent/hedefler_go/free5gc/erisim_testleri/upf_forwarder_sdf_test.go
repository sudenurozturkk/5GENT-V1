package forwarder

import (
	"testing"

	"github.com/wmnsk/go-pfcp/ie"
)

// Kütüphanedeki SDFFilterFields.UnmarshalBinary paniğini tetikleyen yük biçimleri UPF'in PDI yolundan geçirilir.
func TestSDFErisim(t *testing.T) {
	yukler := [][]byte{
		{},                                     // boş
		{0x01},                                 // yalnız bayrak
		{0x01, 0x00},                           // bayrak + yedek
		{0x01, 0x00, 0x00, 0x17, 0x31, 0x30},   // FD, FDLength=23 > kalan (kütüphanede sdf-filter.go:190)
		{0x03, 0x00, 0x00, 0x02, 0x31, 0x30},   // FD+TTC, FD tam, TTC eksik
		{0x11, 0x00, 0x00, 0x00},               // FD(0)+BID, BID eksik
	}
	g := &Gtp5g{}
	for i, y := range yukler {
		func() {
			defer func() {
				if p := recover(); p != nil {
					t.Errorf("yük %d: UPF newPdi PANİK: %v", i, p)
				}
			}()
			pdi := ie.NewPDI(ie.NewSourceInterface(ie.SrcInterfaceAccess), ie.New(ie.SDFFilter, y))
			_, err := g.newPdi(pdi)
			t.Logf("yük %d (%x): hata=%v", i, y, err)
		}()
	}
}
