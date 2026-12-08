// 5GENT düz (modelsiz) go-fuzz harness'i: wmnsk/go-pfcp. Kopyada message/ dizinine konur.
// SMF (receiver) ve UPF (main döngüsü) alınan UDP yükünü message.Parse ile çözer; işleyiciler ardından IE
// erişimcilerini (NodeID(), FSEID(), CreatePDR alt IE'leri...) çağırır. Harness Parse'tan sonra, ayrıştırılmış
// mesajdaki her *ie.IE üzerinde argümansız, hata döndüren erişimcileri yansıma ile çağırır (modelsiz süpürme).
package message_test

import (
	"reflect"
	"testing"

	"github.com/wmnsk/go-pfcp/ie"
	"github.com/wmnsk/go-pfcp/message"
)

var ieTip = reflect.TypeOf((*ie.IE)(nil))
var hataTip = reflect.TypeOf((*error)(nil)).Elem()

// erisimciler: *ie.IE üzerindeki argümansız ve son dönüşü error olan yöntemler (bir kez hesaplanır).
var erisimciler = func() []int {
	var out []int
	for i := 0; i < ieTip.NumMethod(); i++ {
		m := ieTip.Method(i).Type // alıcı dahil
		if m.NumIn() == 1 && m.NumOut() >= 1 && m.Out(m.NumOut()-1) == hataTip {
			out = append(out, i)
		}
	}
	return out
}()

func supur(v reflect.Value, derinlik int) {
	if derinlik > 6 || !v.IsValid() {
		return
	}
	switch v.Kind() {
	case reflect.Ptr:
		if v.IsNil() {
			return
		}
		if v.Type() == ieTip {
			for _, i := range erisimciler {
				v.Method(i).Call(nil)
			}
			return
		}
		supur(v.Elem(), derinlik+1)
	case reflect.Struct:
		for i := 0; i < v.NumField(); i++ {
			if v.Type().Field(i).IsExported() {
				supur(v.Field(i), derinlik+1)
			}
		}
	case reflect.Slice:
		for i := 0; i < v.Len() && i < 64; i++ {
			supur(v.Index(i), derinlik+1)
		}
	}
}

func FuzzDuzPFCP(f *testing.F) {
	f.Add([]byte{0x20, 0x01, 0x00, 0x0c, 0x00, 0x00, 0x01, 0x00, 0x00, 0x60, 0x00, 0x04, 0xe1, 0x2a, 0x00, 0x00})
	f.Fuzz(func(t *testing.T, b []byte) {
		m, err := message.Parse(b)
		if err != nil {
			return
		}
		supur(reflect.ValueOf(m), 0)
	})
}
